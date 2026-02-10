"""Graph traversal utilities for execution planning.

Provides functions to compute the execution order of pipeline stages
using depth-first post-order traversal (topological sort), extract
subgraphs for targeted reproduction, and filter frozen stages.
"""

import logging
from typing import Optional

import networkx as nx
from funcy import ldistinct

from src.stages.stage import Stage

logger = logging.getLogger(__name__)


def get_active_graph(graph: nx.DiGraph) -> nx.DiGraph:
    """Create a copy of the graph with frozen stages disconnected.

    Frozen stages remain as nodes but lose their outgoing dependency
    edges, so they act as fixed inputs that are never re-executed.

    Args:
        graph: The full dependency graph.

    Returns:
        A new graph with frozen stage edges removed.
    """
    active = graph.copy()
    for node in list(active.nodes):
        stage: Stage = active.nodes[node].get("stage")
        if stage and stage.frozen:
            # Remove edges going OUT from frozen node (its dependents still exist
            # but won't trigger re-execution of the frozen stage)
            edges_to_remove = list(active.in_edges(node))
            active.remove_edges_from(edges_to_remove)
            logger.debug("Frozen stage '%s': removed %d incoming edges", node, len(edges_to_remove))
    return active


def get_subgraph(
    graph: nx.DiGraph,
    nodes: list[str],
    pipeline: bool = False,
    downstream: bool = False,
) -> nx.DiGraph:
    """Extract a subgraph relevant to the given target nodes.

    Args:
        graph: The full dependency graph.
        nodes: Target stage names.
        pipeline: If True, include entire connected pipelines containing targets.
        downstream: If True, include downstream stages (dependents) instead
            of upstream stages (dependencies).

    Returns:
        Subgraph containing the relevant stages.
    """
    relevant_nodes: set[str] = set()

    for node in nodes:
        if node not in graph:
            logger.warning("Stage '%s' not found in graph, skipping", node)
            continue

        if pipeline:
            # Include entire connected component
            for comp in nx.weakly_connected_components(graph):
                if node in comp:
                    relevant_nodes.update(comp)
                    break
        elif downstream:
            # Include dependents (stages that consume this stage's outputs).
            # In our graph, edges go from dependent -> dependency.
            # Dependents of node = predecessors in original = nodes with edge TO node.
            relevant_nodes.add(node)
            relevant_nodes.update(nx.ancestors(graph, node))
        else:
            # Include dependencies (stages that produce this stage's inputs).
            # In our graph, edges go from dependent -> dependency.
            # Dependencies of node = successors/descendants in original graph.
            relevant_nodes.add(node)
            relevant_nodes.update(nx.descendants(graph, node))

    subgraph = graph.subgraph(relevant_nodes).copy()
    logger.debug(
        "Extracted subgraph: %d/%d stages (pipeline=%s, downstream=%s)",
        subgraph.number_of_nodes(),
        graph.number_of_nodes(),
        pipeline,
        downstream,
    )
    return subgraph


def plan_repro(
    graph: nx.DiGraph,
    stages: Optional[list[str]] = None,
    pipeline: bool = False,
    downstream: bool = False,
) -> list[str]:
    """Plan the execution order for pipeline reproduction.

    Uses DFS post-order traversal to produce a topological ordering
    where all dependencies are executed before their dependents.

    Args:
        graph: The full dependency graph.
        stages: Target stage names. If None, all stages are planned.
        pipeline: Include entire pipelines containing targets.
        downstream: Include downstream stages of targets.

    Returns:
        Ordered list of stage names to execute (dependencies first).

    Examples:
        >>> plan = plan_repro(graph, stages=["train"])
        >>> # Returns: ["prepare", "featurize", "train"]
    """
    active = get_active_graph(graph)

    if stages:
        active = get_subgraph(active, stages, pipeline=pipeline, downstream=downstream)

    # DFS post-order gives us dependencies before dependents
    execution_order = list(nx.dfs_postorder_nodes(active))

    # Deduplicate while preserving order
    execution_order = ldistinct(execution_order)

    logger.info("Execution plan: %s", " -> ".join(execution_order))
    return execution_order
