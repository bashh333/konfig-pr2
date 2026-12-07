"""Module for rendering dependency graph to D2 diagram syntax."""

import os
import shutil
import subprocess
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional, Set

from src.graph import DependencyGraph

TREE_MID = "├── "
TREE_LAST = "└── "
TREE_PIPE = "│   "
TREE_SPACE = "    "
REPEAT_MARK = " (see above)"
CYCLE_MARK = " (cycle)"
ROOT_FILL = "#87ceeb"
ROOT_STROKE = "#1e90ff"
CYCLE_STYLE = "{style.stroke: red; style.stroke-dash: 3; style.bold: true}"
D2_TIMEOUT = 60


class VisualizerError(Exception):
    """Exception raised when diagram files cannot be produced."""


def _format_d2_node(node_name: str) -> str:
    """Format safe node name identifier for D2 syntax."""
    escaped = node_name.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _format_edge_statement(source: str, target: str, is_cycle: bool) -> str:
    """Format single D2 edge with optional cycle styling."""
    src = _format_d2_node(source)
    dst = _format_d2_node(target)
    if is_cycle:
        return f"{src} -> {dst}: (cycle) {CYCLE_STYLE}"
    return f"{src} -> {dst}"


def _node_declarations(
    graph: DependencyGraph, labels: Optional[Dict[str, str]]
) -> List[str]:
    """Declare every node, attaching version label when available."""
    lines: List[str] = []
    for node in sorted(graph.nodes):
        extra = (labels or {}).get(node, "")
        caption = f"{node} {extra}".strip()
        lines.append(f"{_format_d2_node(node)}: {_format_d2_node(caption)}")
    return lines


def render_d2(
    graph: DependencyGraph, labels: Optional[Dict[str, str]] = None
) -> str:
    """Generate D2 diagram source text from dependency graph."""
    root = _format_d2_node(graph.root)
    lines: List[str] = ["direction: right"]
    lines.extend(_node_declarations(graph, labels))
    lines.append(f'{root}.style.fill: "{ROOT_FILL}"')
    lines.append(f'{root}.style.stroke: "{ROOT_STROKE}"')

    for parent in sorted(graph.edges.keys()):
        for child in sorted(graph.edges[parent]):
            is_cyclic = (parent, child) in graph.cycles
            lines.append(_format_edge_statement(parent, child, is_cyclic))

    return "\n".join(lines)


def _tree_lines(
    graph: DependencyGraph,
    node: str,
    prefix: str,
    expanded: Set[str],
) -> List[str]:
    """Recursively build ASCII tree lines for children of node."""
    lines: List[str] = []
    children = graph.edges.get(node, [])
    for index, child in enumerate(children):
        is_last = index == len(children) - 1
        branch = TREE_LAST if is_last else TREE_MID
        repeated = bool(graph.edges.get(child)) and child in expanded
        is_cycle = (node, child) in graph.cycles
        mark = CYCLE_MARK if is_cycle else (REPEAT_MARK if repeated else "")
        lines.append(f"{prefix}{branch}{child}{mark}")
        if is_cycle or repeated:
            continue
        expanded.add(child)
        deeper = prefix + (TREE_SPACE if is_last else TREE_PIPE)
        lines.extend(_tree_lines(graph, child, deeper, expanded))
    return lines


def render_ascii_tree(graph: DependencyGraph) -> str:
    """Render dependency graph as ASCII tree starting at the root.

    Packages already expanded above are marked and not expanded again,
    edges closing a cycle are marked as cycles.
    """
    lines = [graph.root]
    lines.extend(_tree_lines(graph, graph.root, "", {graph.root}))
    return "\n".join(lines)


def write_text(path: str, content: str) -> None:
    """Write text file, creating parent directories when needed."""
    folder = os.path.dirname(path)
    try:
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
    except OSError as err:
        raise VisualizerError(f"Cannot write file {path}: {err}") from err


def render_with_d2_cli(d2_path: str, image_path: str) -> bool:
    """Render .d2 file with official d2 CLI if it is installed."""
    executable = shutil.which("d2")
    if executable is None:
        return False
    try:
        subprocess.run(
            [executable, d2_path, image_path],
            check=True,
            capture_output=True,
            timeout=D2_TIMEOUT,
        )
    except (subprocess.SubprocessError, OSError) as err:
        raise VisualizerError(f"d2 CLI failed: {err}") from err
    return True


def open_in_viewer(path: str) -> bool:
    """Open image in the default viewer (browser), return success."""
    uri = Path(path).resolve().as_uri()
    try:
        return webbrowser.open(uri)
    except webbrowser.Error:
        return False
