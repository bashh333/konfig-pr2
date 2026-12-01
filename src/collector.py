"""Module for collecting direct dependencies of Rust (Cargo) packages.

Data is read from the crates.io HTTP Sparse Index. Each index file is a
JSON Lines document: one line per published version with its list of
dependencies and their version requirements.
"""

import json
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.request

from src.semver import SemverError, select_best

PREFIX_ONE = 1
PREFIX_TWO = 2
PREFIX_THREE = 3
KIND_NORMAL = "normal"
HTTP_TIMEOUT = 15
HTTP_NOT_FOUND = 404
MAX_ATTEMPTS = 3
RETRY_DELAY = 1.0
USER_AGENT = "CargoDependencyVisualizer/1.0 (educational project)"

DependencySpec = Tuple[str, str]


class CollectorError(Exception):
    """Exception raised for dependency collection errors."""


def get_crates_io_prefix(pkg_name: str) -> str:
    """Compute sparse index path prefix for given package name."""
    lower_name = pkg_name.lower()
    name_len = len(lower_name)

    if name_len == PREFIX_ONE:
        return f"1/{lower_name}"
    if name_len == PREFIX_TWO:
        return f"2/{lower_name}"
    if name_len == PREFIX_THREE:
        first_char = lower_name[0]
        return f"3/{first_char}/{lower_name}"

    part1 = lower_name[:2]
    part2 = lower_name[2:4]
    return f"{part1}/{part2}/{lower_name}"


def build_package_url(base_url: str, pkg_name: str) -> str:
    """Build full URL to package file in sparse index."""
    clean_base = base_url.rstrip("/")
    prefix = get_crates_io_prefix(pkg_name)
    return f"{clean_base}/{prefix}"


def _download(url: str) -> str:
    """Perform single HTTP GET request and return decoded body."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        return resp.read().decode("utf-8")


def fetch_package_lines(url: str) -> List[str]:
    """Fetch raw lines of package metadata, retrying network failures."""
    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw_data = _download(url)
            return [line.strip() for line in raw_data.splitlines() if line]
        except urllib.error.HTTPError as err:
            if err.code == HTTP_NOT_FOUND:
                raise CollectorError(
                    f"Package not found in index (HTTP 404): {url}"
                ) from err
            last_error = err
        except (urllib.error.URLError, OSError) as err:
            last_error = err
        if attempt < MAX_ATTEMPTS:
            time.sleep(RETRY_DELAY * attempt)
    raise CollectorError(
        f"Network error after {MAX_ATTEMPTS} attempts for {url}: {last_error}"
    ) from last_error


def parse_index_entries(lines: List[str]) -> List[Dict[str, Any]]:
    """Parse JSON Lines of sparse index file into version entries."""
    entries: List[Dict[str, Any]] = []
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict) and "vers" in entry:
            entries.append(entry)
    return entries


def find_version_entry(
    entries: List[Dict[str, Any]], version: str, pkg_name: str = "package"
) -> Dict[str, Any]:
    """Return index entry for exact version or raise CollectorError."""
    for entry in entries:
        if entry.get("vers") == version:
            return entry
    raise CollectorError(
        f"Version '{version}' of '{pkg_name}' not found in metadata"
    )


def _is_normal_dependency(dep: Dict[str, Any]) -> bool:
    """Check if dependency kind is normal and not optional."""
    kind = dep.get("kind") or KIND_NORMAL
    if kind != KIND_NORMAL:
        return False
    if dep.get("optional", False):
        return False
    return True


def extract_dependencies(entry: Dict[str, Any]) -> List[DependencySpec]:
    """Extract (crate name, version requirement) of normal dependencies.

    Renamed dependencies store the real crate name in the 'package' field,
    while 'name' holds the alias used in the source code.
    """
    specs: List[DependencySpec] = []
    seen = set()
    for dep in entry.get("deps", []):
        if not _is_normal_dependency(dep):
            continue
        crate = dep.get("package") or dep.get("name")
        if not crate or crate in seen:
            continue
        seen.add(crate)
        specs.append((crate, dep.get("req", "*")))
    return specs


def parse_version_deps(lines: List[str], target_version: str) -> List[str]:
    """Find specific version in metadata lines and return its dependencies."""
    entry = find_version_entry(parse_index_entries(lines), target_version)
    return [name for name, _ in extract_dependencies(entry)]


def resolve_version(
    entries: List[Dict[str, Any]], requirement: str, pkg_name: str
) -> str:
    """Pick highest version matching requirement, preferring non-yanked."""
    active = [e["vers"] for e in entries if not e.get("yanked", False)]
    every = [e["vers"] for e in entries]
    try:
        chosen = select_best(active, requirement)
        chosen = chosen or select_best(every, requirement)
    except SemverError as err:
        raise CollectorError(f"{pkg_name}: {err}") from err
    if chosen is None:
        raise CollectorError(
            f"No version of '{pkg_name}' matches requirement '{requirement}'"
        )
    return chosen


def get_direct_dependencies(
    repo_url: str, pkg_name: str, pkg_ver: str
) -> List[str]:
    """Fetch direct dependencies for given package version."""
    url = build_package_url(repo_url, pkg_name)
    lines = fetch_package_lines(url)
    return parse_version_deps(lines, pkg_ver)


class CratesIoProvider:
    """Dependency provider resolving a concrete version for every crate.

    The root crate uses the version from configuration. Every transitive
    crate gets the highest published version that satisfies the
    requirement declared by the first package that depends on it (in BFS
    order), mirroring how Cargo picks versions for a fresh lockfile.
    """

    def __init__(self, repo_url: str, root: str, root_version: str) -> None:
        """Initialize provider with index URL and root package version."""
        self.repo_url = repo_url
        self.versions: Dict[str, str] = {root: root_version}
        self.requirements: Dict[str, str] = {}
        self._entries: Dict[str, List[Dict[str, Any]]] = {}
        self._deps: Dict[str, List[str]] = {}

    def _load_entries(self, pkg_name: str) -> List[Dict[str, Any]]:
        """Download (once) and parse index entries of a crate."""
        if pkg_name not in self._entries:
            url = build_package_url(self.repo_url, pkg_name)
            self._entries[pkg_name] = parse_index_entries(
                fetch_package_lines(url)
            )
        return self._entries[pkg_name]

    def resolve(self, pkg_name: str) -> str:
        """Return concrete version selected for the crate."""
        if pkg_name not in self.versions:
            requirement = self.requirements.get(pkg_name, "*")
            entries = self._load_entries(pkg_name)
            self.versions[pkg_name] = resolve_version(
                entries, requirement, pkg_name
            )
        return self.versions[pkg_name]

    def __call__(self, pkg_name: str) -> List[str]:
        """Return names of direct dependencies of the crate."""
        if pkg_name in self._deps:
            return self._deps[pkg_name]
        version = self.resolve(pkg_name)
        entries = self._load_entries(pkg_name)
        entry = find_version_entry(entries, version, pkg_name)
        specs = extract_dependencies(entry)
        for dep_name, requirement in specs:
            self.requirements.setdefault(dep_name, requirement)
        self._deps[pkg_name] = [name for name, _ in specs]
        return self._deps[pkg_name]

    def label(self, pkg_name: str) -> str:
        """Return human-readable version label for the crate."""
        if pkg_name in self.versions:
            return f"v{self.versions[pkg_name]}"
        return self.requirements.get(pkg_name, "")
