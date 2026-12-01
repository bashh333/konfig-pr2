"""Module for computing dependency loading and compilation order."""

from typing import Dict, List, Tuple

from src.graph import DependencyGraph

ZERO_PREREQS = 0


def _build_prerequisite_map(
    graph: DependencyGraph,
) -> Tuple[Dict[str, int], Dict[str, List[str]]]:
    """Count unloaded dependencies and collect reverse dependency map.

    Edges that close a cycle are skipped: they cannot be satisfied by any
    order, so the cycle is broken at the edge found by DFS.
    """
    prereq_counts: Dict[str, int] = {node: 0 for node in graph.nodes}
    dependents: Dict[str, List[str]] = {node: [] for node in graph.nodes}

    for parent, children in graph.edges.items():
        for child in children:
            if (parent, child) in graph.cycles:
                continue
            prereq_counts[parent] += 1
            dependents[child].append(parent)

    return prereq_counts, dependents


def compute_loading_order(
    graph: DependencyGraph,
) -> Tuple[List[str], bool]:
    """Compute topological loading order where dependencies come first.

    Kahn's algorithm: packages without unloaded dependencies are loaded
    first (alphabetically among equals), then their dependents are
    unlocked. Returns the order and a flag telling whether cycles exist.
    """
    prereq_counts, dependents = _build_prerequisite_map(graph)

    ready_queue: List[str] = [
        node
        for node in sorted(graph.nodes)
        if prereq_counts[node] == ZERO_PREREQS
    ]

    order: List[str] = []
    while ready_queue:
        current = ready_queue.pop(0)
        order.append(current)

        for dep in sorted(dependents[current]):
            prereq_counts[dep] -= 1
            if prereq_counts[dep] == ZERO_PREREQS:
                ready_queue.append(dep)

    has_cycle = bool(graph.cycles) or len(order) != len(graph.nodes)
    return order, has_cycle
