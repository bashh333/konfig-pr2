"""Unit tests for dependency graph construction and recursive BFS."""

import unittest

from src.graph import (
    GraphError,
    build_dependency_graph,
    load_test_repository,
    parse_test_repository_content,
)

DEPTH_ZERO = 0
DEPTH_ONE = 1
DEPTH_TWO = 2
DEPTH_MAX = 10


def provider_for(adj):
    """Create dependency provider over adjacency dictionary."""
    return lambda name: adj.get(name, [])


class TestGraph(unittest.TestCase):
    """Test suite for recursive BFS and test repository parsing."""

    def test_parse_test_repo_arrows(self):
        """Test parsing adjacency representation with arrow syntax."""
        content = "# comment\nA -> B, C\nB -> D\nC -> D"
        adj = parse_test_repository_content(content)
        self.assertEqual(adj["A"], ["B", "C"])
        self.assertEqual(adj["B"], ["D"])
        self.assertEqual(adj["D"], [])

    def test_parse_test_repo_colons(self):
        """Test parsing adjacency representation with colon syntax."""
        adj = parse_test_repository_content("A: B C\nB: D")
        self.assertEqual(adj["A"], ["B", "C"])
        self.assertEqual(adj["B"], ["D"])

    def test_parse_test_repo_rejects_bad_names(self):
        """Package names must be capital Latin letters."""
        with self.assertRaises(GraphError) as ctx:
            parse_test_repository_content("A -> b1")
        self.assertIn("b1", str(ctx.exception))

    def test_bfs_depth_zero(self):
        """Test recursive BFS stopping at depth zero."""
        adj = {"A": ["B", "C"], "B": ["D"]}
        graph = build_dependency_graph("A", DEPTH_ZERO, provider_for(adj))
        self.assertEqual(graph.nodes, {"A"})
        self.assertEqual(graph.edges["A"], [])

    def test_bfs_depth_limits(self):
        """Test recursive BFS respects max depth."""
        adj = {"A": ["B", "C"], "B": ["D"], "D": ["E"]}
        graph = build_dependency_graph("A", DEPTH_ONE, provider_for(adj))
        self.assertEqual(graph.nodes, {"A", "B", "C"})
        graph = build_dependency_graph("A", DEPTH_TWO, provider_for(adj))
        self.assertEqual(graph.nodes, {"A", "B", "C", "D"})

    def test_cycle_detection_with_path(self):
        """Cycle is reported with its edge and full path."""
        adj = {"A": ["B"], "B": ["C"], "C": ["A"]}
        graph = build_dependency_graph("A", DEPTH_MAX, provider_for(adj))
        self.assertEqual(graph.cycles, [("C", "A")])
        self.assertEqual(graph.cycle_paths, [["A", "B", "C", "A"]])

    def test_diamond_is_not_cycle(self):
        """Shared dependency (diamond) must not be reported as cycle."""
        adj = {"A": ["B", "C"], "B": ["D"], "C": ["D"]}
        graph = build_dependency_graph("A", DEPTH_MAX, provider_for(adj))
        self.assertEqual(graph.cycles, [])
        self.assertEqual(graph.edges["C"], ["D"])

    def test_self_loop(self):
        """Package depending on itself is a cycle."""
        adj = {"A": ["A", "B"]}
        graph = build_dependency_graph("A", DEPTH_MAX, provider_for(adj))
        self.assertEqual(graph.cycles, [("A", "A")])

    def test_root_error_is_fatal(self):
        """Failure to read root dependencies raises GraphError."""

        def failing(name):
            """Always fail."""
            raise ValueError(f"boom {name}")

        with self.assertRaises(GraphError):
            build_dependency_graph("A", DEPTH_ONE, failing)

    def test_transitive_error_is_warning(self):
        """Failure on transitive package becomes a warning."""

        def provider(name):
            """Fail only for package B."""
            if name == "B":
                raise ValueError("unavailable")
            return {"A": ["B"]}.get(name, [])

        graph = build_dependency_graph("A", DEPTH_MAX, provider)
        self.assertEqual(graph.nodes, {"A", "B"})
        self.assertEqual(len(graph.warnings), 1)

    def test_load_test_repo_file_not_found(self):
        """Test exception when test file does not exist."""
        with self.assertRaises(GraphError):
            load_test_repository("non_existent_graph_file.txt")


if __name__ == "__main__":
    unittest.main()
