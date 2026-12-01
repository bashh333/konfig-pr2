"""Standalone SVG renderer for dependency graphs (no external tools).

Nodes are placed in columns by their longest distance from the root
(left to right, like ``direction: right`` in D2). Order inside a column
follows the average position of parents to reduce edge crossings.
Edges that close a cycle are drawn as red dashed arcs below the nodes.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from src.graph import DependencyGraph
from src.order import compute_loading_order

CHAR_WIDTH = 7.5
NODE_PADDING = 16
NODE_HEIGHT = 46
MIN_NODE_WIDTH = 70
COLUMN_GAP = 80
ROW_GAP = 22
MARGIN = 30
TITLE_HEIGHT = 40
CYCLE_DIP = 45
SKIP_RISE = 40
LABEL_OFFSET = 14
ARROW_SIZE = 9
ROOT_FILL = "#87ceeb"
ROOT_STROKE = "#1e90ff"
NODE_FILL = "#f5f7fb"
NODE_STROKE = "#5b6b8c"
EDGE_COLOR = "#5b6b8c"
CYCLE_COLOR = "#d62728"
TEXT_COLOR = "#1d2433"
MUTED_TEXT = "#5f6b7a"
FIRST_LAYER = 0
LAYER_STEP = 1

Box = Tuple[float, float, float, float]


@dataclass
class Layout:
    """Computed positions of nodes and overall canvas size."""

    boxes: Dict[str, Box] = field(default_factory=dict)
    layers: Dict[str, int] = field(default_factory=dict)
    width: float = 0.0
    height: float = 0.0


def compute_layers(graph: DependencyGraph) -> Dict[str, int]:
    """Assign each node the longest acyclic distance from the root."""
    order, _ = compute_loading_order(graph)
    layers: Dict[str, int] = {node: FIRST_LAYER for node in graph.nodes}
    for node in reversed(order):
        for child in graph.edges.get(node, []):
            if (node, child) in graph.cycles:
                continue
            layers[child] = max(layers[child], layers[node] + LAYER_STEP)
    return layers


def _group_columns(
    graph: DependencyGraph, layers: Dict[str, int]
) -> List[List[str]]:
    """Group nodes into columns ordered by parents' barycenter."""
    count = max(layers.values()) + LAYER_STEP
    columns: List[List[str]] = [[] for _ in range(count)]
    parents: Dict[str, List[str]] = {node: [] for node in graph.nodes}
    for parent, children in graph.edges.items():
        for child in children:
            parents[child].append(parent)
    rank: Dict[str, float] = {}
    for index in range(count):
        members = [n for n in graph.nodes if layers[n] == index]

        def weight(node: str) -> Tuple[float, str]:
            """Average rank of already placed parents, then name."""
            known = [rank[p] for p in parents[node] if p in rank]
            avg = sum(known) / len(known) if known else 0.0
            return avg, node

        members.sort(key=weight)
        for position, node in enumerate(members):
            rank[node] = position
        columns[index] = members
    return columns


def _node_width(node: str, labels: Dict[str, str]) -> float:
    """Estimate node box width from its longest text line."""
    longest = max(len(node), len(labels.get(node, "")))
    return max(MIN_NODE_WIDTH, longest * CHAR_WIDTH + 2 * NODE_PADDING)


def compute_layout(
    graph: DependencyGraph, labels: Dict[str, str]
) -> Layout:
    """Compute box coordinates for every node of the graph."""
    layers = compute_layers(graph)
    columns = _group_columns(graph, layers)
    tallest = max(len(col) for col in columns)
    content_h = tallest * NODE_HEIGHT + (tallest - 1) * ROW_GAP
    layout = Layout(layers=layers)
    top = MARGIN + TITLE_HEIGHT + SKIP_RISE
    x_pos = float(MARGIN)
    for column in columns:
        col_w = max(_node_width(n, labels) for n in column)
        col_h = len(column) * NODE_HEIGHT + (len(column) - 1) * ROW_GAP
        y_pos = top + (content_h - col_h) / 2
        for node in column:
            width = _node_width(node, labels)
            x_node = x_pos + (col_w - width) / 2
            layout.boxes[node] = (x_node, y_pos, width, NODE_HEIGHT)
            y_pos += NODE_HEIGHT + ROW_GAP
        x_pos += col_w + COLUMN_GAP
    layout.width = x_pos - COLUMN_GAP + MARGIN
    layout.height = top + content_h + CYCLE_DIP + MARGIN
    return layout


def _edge_path(source: Box, target: Box) -> str:
    """Build cubic Bezier path from right side of source to target."""
    x1, y1 = source[0] + source[2], source[1] + source[3] / 2
    x2, y2 = target[0], target[1] + target[3] / 2
    bend = max((x2 - x1) / 2, COLUMN_GAP / 2)
    return (
        f"M{x1:.1f},{y1:.1f} C{x1 + bend:.1f},{y1:.1f} "
        f"{x2 - bend:.1f},{y2:.1f} {x2:.1f},{y2:.1f}"
    )


def _skip_path(source: Box, target: Box, top: float) -> str:
    """Build arc above all nodes for edge spanning several columns.

    Bezier with both control points at height h peaks at 3/4 of the way
    from the endpoints to h, so h is chosen to put the peak above 'top'.
    """
    x1, y1 = source[0] + source[2] * 3 / 4, source[1]
    x2, y2 = target[0] + target[2] / 4, target[1]
    lowest = max(y1, y2)
    peak = top - SKIP_RISE / 2
    high = lowest - (lowest - peak) * 4 / 3
    return (
        f"M{x1:.1f},{y1:.1f} C{x1:.1f},{high:.1f} "
        f"{x2:.1f},{high:.1f} {x2:.1f},{y2:.1f}"
    )


def _cycle_path(source: Box, target: Box) -> Tuple[str, float, float]:
    """Build arc below nodes for an edge closing a cycle (or self-loop)."""
    x1, y1 = source[0] + source[2] / 2, source[1] + source[3]
    x2, y2 = target[0] + target[2] / 2, target[1] + target[3]
    if source == target:
        x1, x2 = source[0] + source[2] * 3 / 4, source[0] + source[2] / 4
    low = max(y1, y2) + CYCLE_DIP
    path = (
        f"M{x1:.1f},{y1:.1f} C{x1:.1f},{low:.1f} "
        f"{x2:.1f},{low:.1f} {x2:.1f},{y2:.1f}"
    )
    apex = max(y1, y2) + CYCLE_DIP * 3 / 4
    return path, (x1 + x2) / 2, apex + LABEL_OFFSET


def _render_edges(graph: DependencyGraph, layout: Layout) -> List[str]:
    """Render SVG elements for all edges."""
    parts: List[str] = []
    top = min(box[1] for box in layout.boxes.values())
    for parent in sorted(graph.edges):
        for child in sorted(graph.edges[parent]):
            src, dst = layout.boxes[parent], layout.boxes[child]
            if (parent, child) not in graph.cycles:
                span = layout.layers[child] - layout.layers[parent]
                path = _edge_path(src, dst)
                if span > LAYER_STEP:
                    path = _skip_path(src, dst, top)
                parts.append(
                    f'<path d="{path}" class="edge" '
                    'marker-end="url(#arrow)"/>'
                )
                continue
            path, label_x, label_y = _cycle_path(src, dst)
            parts.append(
                f'<path d="{path}" class="cycle" '
                'marker-end="url(#arrow-red)"/>'
                f'<text x="{label_x:.1f}" y="{label_y:.1f}" '
                'class="cycle-label">cycle</text>'
            )
    return parts


def _render_node(node: str, box: Box, label: str, is_root: bool) -> str:
    """Render SVG group for a single node box with its labels."""
    x_pos, y_pos, width, height = box
    cls = "node root" if is_root else "node"
    center = x_pos + width / 2
    name_y = y_pos + (height / 2 - 2 if label else height / 2 + 5)
    text = (
        f'<text x="{center:.1f}" y="{name_y:.1f}" class="name">'
        f"{escape(node)}</text>"
    )
    if label:
        text += (
            f'<text x="{center:.1f}" y="{y_pos + height - 10:.1f}" '
            f'class="version">{escape(label)}</text>'
        )
    return (
        f'<g><rect x="{x_pos:.1f}" y="{y_pos:.1f}" width="{width:.1f}" '
        f'height="{height}" rx="8" class="{cls}"/>{text}</g>'
    )


def _svg_header(width: float, height: float, title: str) -> List[str]:
    """Build SVG opening tag, styles, markers and title."""
    marker = (
        '<marker id="{0}" viewBox="0 0 10 10" refX="10" refY="5" '
        f'markerUnits="userSpaceOnUse" markerWidth="{ARROW_SIZE}" '
        f'markerHeight="{ARROW_SIZE}" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="{1}"/></marker>'
    )
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" '
        f'height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}" '
        'font-family="Helvetica, Arial, sans-serif">',
        "<style>"
        f".node{{fill:{NODE_FILL};stroke:{NODE_STROKE};stroke-width:1.5}}"
        f".root{{fill:{ROOT_FILL};stroke:{ROOT_STROKE};stroke-width:2.5}}"
        f".edge{{fill:none;stroke:{EDGE_COLOR};stroke-width:1.4}}"
        f".cycle{{fill:none;stroke:{CYCLE_COLOR};stroke-width:2;"
        "stroke-dasharray:6 4}"
        f".name{{fill:{TEXT_COLOR};font-size:13px;font-weight:600;"
        "text-anchor:middle}"
        f".version{{fill:{MUTED_TEXT};font-size:11px;text-anchor:middle}}"
        f".cycle-label{{fill:{CYCLE_COLOR};font-size:11px;"
        "font-weight:600;text-anchor:middle}"
        f".title{{fill:{TEXT_COLOR};font-size:16px;font-weight:700}}"
        "</style>",
        "<defs>" + marker.format("arrow", EDGE_COLOR)
        + marker.format("arrow-red", CYCLE_COLOR) + "</defs>",
        f'<rect width="{width:.0f}" height="{height:.0f}" fill="#ffffff"/>',
        f'<text x="{MARGIN}" y="{MARGIN + 16}" class="title">'
        f"{escape(title)}</text>",
    ]


def render_svg(
    graph: DependencyGraph, labels: Optional[Dict[str, str]] = None
) -> str:
    """Render dependency graph into a standalone SVG document."""
    labels = labels or {}
    layout = compute_layout(graph, labels)
    title = f"Dependency graph of {graph.root}"
    if graph.cycles:
        title += f" (cycles: {len(graph.cycles)})"
    parts = _svg_header(layout.width, layout.height, title)
    parts.extend(_render_edges(graph, layout))
    for node in sorted(graph.nodes):
        parts.append(
            _render_node(
                node,
                layout.boxes[node],
                labels.get(node, ""),
                node == graph.root,
            )
        )
    parts.append("</svg>")
    return "\n".join(parts)
