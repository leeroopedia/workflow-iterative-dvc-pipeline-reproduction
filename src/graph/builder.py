"""Dependency graph construction from stage definitions.

Builds a NetworkX DiGraph where nodes are stage names and edges represent
dependency relationships (an edge from A to B means A depends on an output of B).
Validates the graph for cycles and overlapping outputs.
"""

import logging
from typing import Any

import networkx as nx

from src.stages.stage import Stage

logger = logging.getLogger(__name__)


class CyclicGraphError(Exception):
    """Raised when the pipeline graph contains a cycle."""


class OverlappingOutputError(Exception):
    """Raised when two stages produce the same output path."""


def build_graph(stages: dict[str, Stage]) -> nx.DiGraph:
    """Build a directed acyclic graph from stage definitions.

    Nodes are stage names. An edge from stage A to stage B means
    "A depends on an output of B" (B must run before A).

    Args:
        stages: Dictionary mapping stage names to Stage objects.

    Returns:
        Validated NetworkX DiGraph.

    Raises:
        CyclicGraphError: If the graph contains a cycle.
        OverlappingOutputError: If two stages declare the same output.
    """
    graph = nx.DiGraph()

    # Build output-to-stage index
    output_index: dict[str, str] = {}
    for name, stage in stages.items():
        graph.add_node(name, stage=stage)
        for out_path in stage.outs:
            if out_path in output_index:
                raise OverlappingOutputError(
                    f"Output '{out_path}' is declared by both "
                    f"'{output_index[out_path]}' and '{name}'"
                )
            output_index[out_path] = name

    # Build dependency edges
    for name, stage in stages.items():
        for dep_path in stage.deps:
            if dep_path in output_index:
                producer = output_index[dep_path]
                if producer != name:
                    graph.add_edge(name, producer)
                    logger.debug("Edge: %s -> %s (via %s)", name, producer, dep_path)

    # Validate acyclicity
    try:
        cycle = nx.find_cycle(graph)
        cycle_stages = " -> ".join(edge[0] for edge in cycle)
        raise CyclicGraphError(f"Pipeline contains a cycle: {cycle_stages}")
    except nx.NetworkXNoCycle:
        pass

    logger.info(
        "Built dependency graph: %d stages, %d edges",
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return graph


def get_pipelines(graph: nx.DiGraph) -> list[nx.DiGraph]:
    """Partition the graph into separate pipelines (connected components).

    Each pipeline is an independent subgraph where stages have no
    cross-pipeline dependencies.

    Args:
        graph: The full dependency graph.

    Returns:
        List of pipeline subgraphs.
    """
    components = list(nx.weakly_connected_components(graph))
    pipelines = [graph.subgraph(comp).copy() for comp in components]
    logger.debug("Found %d independent pipeline(s)", len(pipelines))
    return pipelines


def get_output_index(stages: dict[str, Stage]) -> dict[str, str]:
    """Build a mapping from output paths to their producing stage names.

    Args:
        stages: Dictionary mapping stage names to Stage objects.

    Returns:
        Dictionary mapping output path to stage name.
    """
    index: dict[str, str] = {}
    for name, stage in stages.items():
        for out_path in stage.outs:
            index[out_path] = name
    return index
