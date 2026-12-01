"""Minimal Cargo-compatible semantic version requirement matching.

Cargo dependency requirements (``^1.2``, ``~0.3.1``, ``>=1, <2``,
``1.*``, ``=1.0.195``) are converted into half-open intervals
``[low, high)`` over ``(major, minor, patch)`` tuples. Pre-release
versions are ignored, as Cargo does unless they are requested explicitly.
"""

import re
from typing import List, Optional, Tuple

Version = Tuple[int, int, int]
Interval = Tuple[Version, Optional[Version]]

VERSION_PARTS = 3
ZERO_VERSION: Version = (0, 0, 0)
TILDE_PARTS = 2
ZERO_COMPONENT = 0
WILDCARDS = ("*", "x", "X")

_VERSION_RE = re.compile(
    r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
_COMPARATOR_RE = re.compile(r"^(>=|<=|>|<|=|\^|~)?\s*(.*)$")


class SemverError(Exception):
    """Exception raised for malformed versions or requirements."""


def parse_version(text: str) -> Optional[Version]:
    """Parse release version string, return None for pre-releases."""
    match = _VERSION_RE.match(text.strip())
    if not match:
        raise SemverError(f"Invalid version: '{text}'")
    if match.group(4):
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _parse_partial(text: str) -> List[int]:
    """Parse partial version like '1', '1.2', '1.*' into components."""
    core = re.split(r"[-+]", text.strip(), maxsplit=1)[0]
    parts: List[int] = []
    for piece in core.split("."):
        if piece in WILDCARDS:
            break
        if not piece.isdigit():
            raise SemverError(f"Invalid version requirement part: '{text}'")
        parts.append(int(piece))
    if len(parts) > VERSION_PARTS:
        raise SemverError(f"Too many version components: '{text}'")
    return parts


def _pad(parts: List[int]) -> Version:
    """Pad partial version with zeros to a full version tuple."""
    full = parts + [0] * (VERSION_PARTS - len(parts))
    return full[0], full[1], full[2]


def _bump(parts: List[int]) -> Optional[Version]:
    """Increment last given component (exclusive upper bound)."""
    if not parts:
        return None
    bumped = parts[:-1] + [parts[-1] + 1]
    return _pad(bumped)


def _caret_upper(parts: List[int]) -> Optional[Version]:
    """Compute exclusive upper bound for caret requirement."""
    for idx, value in enumerate(parts):
        if value != ZERO_COMPONENT:
            return _bump(parts[: idx + 1])
    return _bump(parts)


def _comparator_interval(operator: str, parts: List[int]) -> Interval:
    """Convert single comparator into half-open version interval."""
    if operator == "^":
        return _pad(parts), _caret_upper(parts)
    if operator == "~":
        return _pad(parts), _bump(parts[:TILDE_PARTS])
    if operator == "=":
        return _pad(parts), _bump(parts)
    if operator == ">=":
        return _pad(parts), None
    if operator == ">":
        return _bump(parts) or ZERO_VERSION, None
    if operator == "<":
        return ZERO_VERSION, _pad(parts)
    return ZERO_VERSION, _bump(parts)


def _default_operator(version_text: str) -> str:
    """Return implicit operator: wildcard means '=', otherwise caret."""
    if any(mark in version_text for mark in WILDCARDS):
        return "="
    return "^"


def parse_requirement(requirement: str) -> List[Interval]:
    """Parse comma-separated Cargo requirement into intervals."""
    intervals: List[Interval] = []
    for raw in requirement.split(","):
        comparator = raw.strip()
        if not comparator:
            raise SemverError(f"Empty comparator in '{requirement}'")
        match = _COMPARATOR_RE.match(comparator)
        operator, version_text = match.group(1), match.group(2)
        operator = operator or _default_operator(version_text)
        parts = _parse_partial(version_text)
        intervals.append(_comparator_interval(operator, parts))
    return intervals


def matches(version: Version, intervals: List[Interval]) -> bool:
    """Check whether version satisfies all requirement intervals."""
    for low, high in intervals:
        if version < low:
            return False
        if high is not None and version >= high:
            return False
    return True


def select_best(versions: List[str], requirement: str) -> Optional[str]:
    """Return highest release version satisfying requirement."""
    intervals = parse_requirement(requirement)
    best: Optional[Tuple[Version, str]] = None
    for text in versions:
        try:
            parsed = parse_version(text)
        except SemverError:
            continue
        if parsed is None or not matches(parsed, intervals):
            continue
        if best is None or parsed > best[0]:
            best = (parsed, text)
    return best[1] if best else None
