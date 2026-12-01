"""Module for dependency graph construction, recursive BFS and test repo."""

import os
import re
from typing import Callable, Dict, List, Optional, Set, Tuple

INITIAL_DEPTH = 0
DEPTH_INCREMENT = 1
STATE_ACTIVE = "active"
STATE_DONE = "done"
TEST_PACKAGE_RE = re.compile(r"^[A-Z]+$")

DependencyProvider = Callable[[str], List[str]]


class GraphError(Exception):
    """Exception raised for graph construction and traversal errors."""


class DependencyGraph:
    """Represents a directed dependency graph with cycle detection."""

    def __init__(self, root: str) -> None:
        """Initialize empty dependency graph with root node."""
        self.root: str = root
        self.nodes: Set[str] = {root}
        self.edges: Dict[str, List[str]] = {root: []}
        self.cycles: List[Tuple[str, str]] = []
        self.cycle_paths: List[List[str]] = []
        self.warnings: List[str] = []

    def add_node(self, node: str) -> None:
        """Add node to graph if not present."""
        self.nodes.add(node)
        if node not in self.edges:
            self.edges[node] = []

    def add_edge(self, from_node: str, to_node: str) -> None:
        """Add directed edge between nodes."""
        self.add_node(from_node)
        self.add_node(to_node)
        if to_node not in self.edges[from_node]:
            self.edges[from_node].append(to_node)

    def record_cycle(
        self, from_node: str, to_node: str, path: Optional[List[str]] = None
    ) -> None:
        """Record edge closing a cycle and optionally the full cycle path."""
        cycle_pair = (from_node, to_node)
        if cycle_pair not in self.cycles:
            self.cycles.append(cycle_pair)
            if path:
                self.cycle_paths.append(path)


def _fetch_dependencies(
    node: str, graph: DependencyGraph, dep_provider: DependencyProvider
) -> List[str]:
    """Get node dependencies; root failure is fatal, others are warnings."""
    try:
        return dep_provider(node)
    except Exception as err:
        if node == graph.root:
            raise GraphError(
                f"Cannot get dependencies of '{node}': {err}"
            ) from err
        graph.warnings.append(f"{node}: {err}")
        return []


def bfs_recursive(
    current_level: List[str],
    graph: DependencyGraph,
    dep_provider: DependencyProvider,
    visited: Set[str],
    current_depth: int,
    max_depth: int,
) -> None:
    """Traverse dependencies level by level using recursive BFS.

    Each call processes one BFS level and recurses into the next one.
    Already visited packages get an edge but are not expanded again,
    which guarantees termination on cyclic graphs.
    """
    if not current_level or current_depth >= max_depth:
        return

    next_level: List[str] = []
    for node in current_level:
        for dep in _fetch_dependencies(node, graph, dep_provider):
            graph.add_edge(node, dep)
            if dep not in visited:
                visited.add(dep)
                next_level.append(dep)

    bfs_recursive(
        next_level,
        graph,
        dep_provider,
        visited,
        current_depth + DEPTH_INCREMENT,
        max_depth,
    )


def find_cycles(graph: DependencyGraph) -> None:
    """Detect real cycles with DFS: an edge into an active node is a cycle.

    Diamond-shaped dependencies (two packages sharing a dependency) are
    not cycles and are therefore not reported.
    """
    state: Dict[str, str] = {}
    path: List[str] = []

    def visit(node: str) -> None:
        """Depth-first visit marking nodes on current path as active."""
        state[node] = STATE_ACTIVE
        path.append(node)
        for child in graph.edges.get(node, []):
            child_state = state.get(child)
            if child_state == STATE_ACTIVE:
                cycle = path[path.index(child):] + [child]
                graph.record_cycle(node, child, cycle)
            elif child_state is None:
                visit(child)
        path.pop()
        state[node] = STATE_DONE

    visit(graph.root)


def _split_test_line(raw_line: str) -> Tuple[str, str]:
    """Split line by arrow or colon separator."""
    if "->" in raw_line:
        parts = raw_line.split("->", 1)
        return parts[0].strip(), parts[1].strip()
    if ":" in raw_line:
        parts = raw_line.split(":", 1)
        return parts[0].strip(), parts[1].strip()
    return raw_line.strip(), ""


def _check_test_name(name: str, line_num: int) -> None:
    """Ensure test package name consists of capital Latin letters."""
    if not TEST_PACKAGE_RE.match(name):
        raise GraphError(
            f"Line {line_num}: invalid package name '{name}' "
            "(only capital Latin letters A-Z are allowed)"
        )


def parse_test_repository_content(content: str) -> Dict[str, List[str]]:
    """Parse test repository graph mapping packages named with uppercase."""
    adj: Dict[str, List[str]] = {}
    for line_num, line in enumerate(content.splitlines(), start=1):
        line_clean = line.split("#", 1)[0].strip()
        if not line_clean:
            continue
        source, target_str = _split_test_line(line_clean)
        targets = [t for t in re.split(r"[\s,]+", target_str) if t]
        for name in [source] + targets:
            _check_test_name(name, line_num)
        adj.setdefault(source, [])
        for target in targets:
            adj.setdefault(target, [])
            if target not in adj[source]:
                adj[source].append(target)
    return adj


def load_test_repository(file_path: str) -> Dict[str, List[str]]:
    """Load test repository mapping from file."""
    if not os.path.exists(file_path):
        raise GraphError(f"Test repository file does not exist: {file_path}")
    try:
        with open(file_path, "r", encoding="utf-8") as f_handle:
            content = f_handle.read()
    except OSError as err:
        raise GraphError(f"Cannot read test file {file_path}: {err}") from err
    return parse_test_repository_content(content)


def build_dependency_graph(
    root: str,
    max_depth: int,
    dep_provider: DependencyProvider,
) -> DependencyGraph:
    """Build complete dependency graph starting from root package."""
    graph = DependencyGraph(root)
    visited: Set[str] = {root}
    bfs_recursive(
        [root], graph, dep_provider, visited, INITIAL_DEPTH, max_depth
    )
    find_cycles(graph)
    return graph
