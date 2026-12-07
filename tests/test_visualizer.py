"""Unit tests for D2, ASCII tree and SVG rendering."""

import os
import tempfile
import unittest
from unittest.mock import patch

from src.graph import DependencyGraph, find_cycles
from src.svg_render import compute_layers, render_svg
from src.visualizer import (
    open_in_viewer,
    render_ascii_tree,
    render_d2,
    render_with_d2_cli,
    write_text,
)

LAYER_ROOT = 0
LAYER_TWO = 2


def cyclic_graph():
    """Build graph A -> B -> C -> A with shared leaf D."""
    graph = DependencyGraph("A")
    for src, dst in [("A", "B"), ("A", "D"), ("B", "C"), ("C", "A")]:
        graph.add_edge(src, dst)
    find_cycles(graph)
    return graph


class TestVisualizer(unittest.TestCase):
    """Test suite for diagram generation."""

    def test_render_d2_basic(self):
        """Test D2 output contains root styles, labels and edges."""
        graph = DependencyGraph("serde")
        graph.add_edge("serde", "serde_derive")
        output = render_d2(graph, {"serde": "v1.0.195"})

        self.assertIn("direction: right", output)
        self.assertIn('"serde": "serde v1.0.195"', output)
        self.assertIn('"serde".style.fill', output)
        self.assertIn('"serde" -> "serde_derive"', output)

    def test_render_d2_cycle_styling(self):
        """Test D2 output formats cyclic edge with cycle label and red."""
        output = render_d2(cyclic_graph())
        self.assertIn('"C" -> "A": (cycle)', output)
        self.assertIn("stroke: red", output)

    def test_ascii_tree_marks_cycles(self):
        """ASCII tree marks cycle edges and does not loop forever."""
        tree = render_ascii_tree(cyclic_graph())
        self.assertEqual(tree.splitlines()[0], "A")
        self.assertIn("A (cycle)", tree)

    def test_layers_follow_longest_path(self):
        """Node layer equals longest acyclic distance from root."""
        layers = compute_layers(cyclic_graph())
        self.assertEqual(layers["A"], LAYER_ROOT)
        self.assertEqual(layers["C"], LAYER_TWO)

    def test_render_svg(self):
        """SVG contains every node, labels and cycle marker."""
        svg = render_svg(cyclic_graph(), {"A": "v1.0.0"})
        self.assertTrue(svg.startswith("<svg"))
        self.assertTrue(svg.rstrip().endswith("</svg>"))
        for name in ("A", "B", "C", "D", "v1.0.0"):
            self.assertIn(f">{name}</text>", svg)
        self.assertIn('class="cycle"', svg)

    def test_write_text_creates_dirs(self):
        """write_text creates missing parent directories."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sub", "graph.d2")
            write_text(path, "a -> b")
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "a -> b\n")

    @patch("src.visualizer.shutil.which", return_value=None)
    def test_d2_cli_optional(self, _which):
        """Missing d2 CLI is not an error, rendering is skipped."""
        self.assertFalse(render_with_d2_cli("graph.d2", "graph.png"))

    @patch("src.visualizer.webbrowser.open", return_value=True)
    def test_open_in_viewer_uses_file_uri(self, browser_open):
        """Image is opened in the default viewer by absolute file URI."""
        self.assertTrue(open_in_viewer("output/graph.svg"))
        uri = browser_open.call_args[0][0]
        self.assertTrue(uri.startswith("file://"))
        self.assertTrue(uri.endswith("/output/graph.svg"))


if __name__ == "__main__":
    unittest.main()
