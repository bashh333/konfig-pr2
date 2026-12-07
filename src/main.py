"""Main CLI entry point for Cargo dependency graph visualizer."""

import argparse
import os
import sys
from typing import Callable, Dict, List, Optional, Sequence

from src.collector import CollectorError, CratesIoProvider
from src.config import Config, ConfigError, load_config
from src.graph import (
    DependencyGraph,
    GraphError,
    build_dependency_graph,
    load_test_repository,
)
from src.order import compute_loading_order
from src.svg_render import render_svg
from src.visualizer import (
    VisualizerError,
    render_ascii_tree,
    render_d2,
    open_in_viewer,
    render_with_d2_cli,
    write_text,
)

STAGE_ONE = 1
STAGE_TWO = 2
STAGE_THREE = 3
STAGE_FOUR = 4
STAGE_FIVE = 5
STAGES = (STAGE_ONE, STAGE_TWO, STAGE_THREE, STAGE_FOUR, STAGE_FIVE)
EXIT_OK = 0
EXIT_ERR = 1
DEFAULT_OUTPUT_DIR = "output"

Provider = Callable[[str], List[str]]


def parse_args(args: Sequence[str]) -> argparse.Namespace:
    """Parse CLI arguments for configuration path and execution stage."""
    parser = argparse.ArgumentParser(
        description="Cargo dependency graph visualizer (Variant 22)."
    )
    parser.add_argument(
        "-c",
        "--config",
        dest="config_path",
        default="config.toml",
        help="Path to TOML configuration file",
    )
    parser.add_argument(
        "-s",
        "--stage",
        dest="stage",
        type=int,
        choices=STAGES,
        default=STAGE_FIVE,
        help="Pipeline stage to execute (1 to 5, default: 5)",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        help="Stage 5: base path for .d2/.svg files "
        "(default: output/<package_name>)",
    )
    parser.add_argument(
        "--no-open",
        dest="open_image",
        action="store_false",
        help="Stage 5: do not open the SVG image after saving",
    )
    return parser.parse_args(args)


def _create_test_provider(repo_path: str) -> Provider:
    """Create provider reading the graph from a test repository file."""
    test_adj = load_test_repository(repo_path)

    def provider(name: str) -> List[str]:
        """Return dependencies of a test package."""
        if name not in test_adj:
            raise GraphError(
                f"Package '{name}' not found in test repository {repo_path}"
            )
        return test_adj[name]

    return provider


def create_dep_provider(config: Config) -> Provider:
    """Create dependency provider function based on test_mode."""
    if config.test_mode:
        return _create_test_provider(config.repo_url)
    return CratesIoProvider(
        config.repo_url, config.package_name, config.package_version
    )


def collect_labels(provider: Provider, graph: DependencyGraph) -> Dict:
    """Collect version labels of nodes when provider knows them."""
    if not isinstance(provider, CratesIoProvider):
        return {}
    return {node: provider.label(node) for node in graph.nodes}


def run_stage_one(config: Config) -> None:
    """Print configuration parameters in key-value format."""
    for key, val in config.to_dict().items():
        print(f"{key}: {val}")


def run_stage_two(config: Config, provider: Provider) -> None:
    """Fetch and print direct dependencies for specified package."""
    deps = provider(config.package_name)
    print(
        f"Direct dependencies for {config.package_name} "
        f"{config.package_version}:"
    )
    if not deps:
        print("  (no dependencies)")
    requirements = getattr(provider, "requirements", {})
    for dep in deps:
        req = requirements.get(dep)
        print(f"  - {dep} {req}" if req else f"  - {dep}")


def _format_cycles(graph: DependencyGraph) -> List[str]:
    """Format detected cycles as readable paths."""
    if graph.cycle_paths:
        return [" -> ".join(path) for path in graph.cycle_paths]
    return [f"{src} -> {dst}" for src, dst in graph.cycles]


def run_stage_three(graph: DependencyGraph) -> None:
    """Print built dependency graph nodes and detected cycles."""
    print(f"Graph nodes ({len(graph.nodes)}): {sorted(graph.nodes)}")
    for parent in sorted(graph.edges.keys()):
        print(f"  {parent} -> {graph.edges[parent]}")
    if not graph.cycles:
        print("Cycles detected: none")
    for cycle in _format_cycles(graph):
        print(f"Cycle detected: {cycle}")


def run_stage_four(graph: DependencyGraph) -> None:
    """Compute and display topological loading order of dependencies."""
    order, has_cycle = compute_loading_order(graph)
    print("Loading order (dependencies first):")
    for idx, pkg in enumerate(order, start=1):
        print(f"  {idx}. {pkg}")
    if has_cycle:
        print("Warning: cycles detected, cycle-closing edges ignored:")
        for src, dst in graph.cycles:
            print(f"  ignored edge {src} -> {dst}")


def run_stage_five(
    graph: DependencyGraph, labels: Dict, output_base: str, open_image: bool
) -> None:
    """Print D2, save .d2 and .svg files and open the SVG image."""
    d2_output = render_d2(graph, labels)
    print("=== D2 Diagram Output ===")
    print(d2_output)
    print("=== ASCII tree ===")
    print(render_ascii_tree(graph))

    d2_path = f"{output_base}.d2"
    svg_path = f"{output_base}.svg"
    write_text(d2_path, d2_output)
    write_text(svg_path, render_svg(graph, labels))
    print("=== Visualization files ===")
    print(f"  D2 source: {os.path.abspath(d2_path)}")
    print(f"  SVG image: {os.path.abspath(svg_path)}")
    d2_svg_path = f"{output_base}.d2.svg"
    if render_with_d2_cli(d2_path, d2_svg_path):
        print(f"  SVG rendered by d2 CLI: {os.path.abspath(d2_svg_path)}")
    if open_image and not open_in_viewer(svg_path):
        print("  Cannot open the image automatically, open the file above")


def _print_warnings(graph: DependencyGraph) -> None:
    """Report non-fatal problems met while building the graph."""
    for warning in graph.warnings:
        sys.stderr.write(f"Warning: {warning}\n")


def run_graph_stage(
    args: argparse.Namespace, config: Config, provider: Provider
) -> None:
    """Build dependency graph and run stage 3, 4 or 5 on it."""
    graph = build_dependency_graph(
        config.package_name, config.max_depth, provider
    )
    if args.stage == STAGE_THREE:
        run_stage_three(graph)
    elif args.stage == STAGE_FOUR:
        run_stage_four(graph)
    else:
        default_base = os.path.join(DEFAULT_OUTPUT_DIR, config.package_name)
        output_base = args.output or default_base
        labels = collect_labels(provider, graph)
        run_stage_five(graph, labels, output_base, args.open_image)
    _print_warnings(graph)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run CLI application pipeline."""
    if argv is None:
        argv = sys.argv[1:]
    args = parse_args(argv)

    try:
        config = load_config(args.config_path)
        if args.stage == STAGE_ONE:
            run_stage_one(config)
            return EXIT_OK
        provider = create_dep_provider(config)
        if args.stage == STAGE_TWO:
            run_stage_two(config, provider)
        else:
            run_graph_stage(args, config, provider)
        return EXIT_OK
    except (ConfigError, GraphError, CollectorError, VisualizerError) as err:
        sys.stderr.write(f"Error: {err}\n")
        return EXIT_ERR


if __name__ == "__main__":
    sys.exit(main())
