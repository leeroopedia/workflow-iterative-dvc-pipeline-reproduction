"""Error handling strategies for pipeline reproduction.

Defines the three error modes (fail, keep-going, ignore) and helper
functions for propagating failure state through the dependency graph.
"""

import logging
from enum import Enum
from typing import Optional

import networkx as nx

logger = logging.getLogger(__name__)


class ErrorMode(str, Enum):
    """How to handle stage execution failures during reproduction."""

    FAIL = "fail"
    """Stop immediately on the first failure."""

    KEEP_GOING = "keep-going"
    """Skip dependents of failed stages, but continue independent branches."""

    IGNORE = "ignore"
    """Continue all execution regardless of failures."""


def get_downstream_stages(
    graph: nx.DiGraph, failed_stage: str
) -> set[str]:
    """Find all stages that transitively depend on a failed stage.

    These stages should be skipped when using KEEP_GOING error mode,
    since their inputs are not available.

    Args:
        graph: The dependency graph (edges point from dependent to dependency).
        failed_stage: Name of the stage that failed.

    Returns:
        Set of stage names that depend on the failed stage.
    """
    # In our graph, edges go from dependent -> dependency.
    # We need stages that have failed_stage as a transitive dependency.
    reversed_graph = graph.reverse()
    if failed_stage not in reversed_graph:
        return set()

    downstream = set(nx.dfs_postorder_nodes(reversed_graph, failed_stage))
    downstream.discard(failed_stage)

    if downstream:
        logger.info(
            "Stages downstream of failed '%s': %s",
            failed_stage,
            ", ".join(sorted(downstream)),
        )

    return downstream


def should_skip_stage(
    stage_name: str,
    failed_stages: set[str],
    error_mode: ErrorMode,
    graph: Optional[nx.DiGraph] = None,
) -> bool:
    """Determine if a stage should be skipped due to upstream failures.

    Args:
        stage_name: Name of the stage to check.
        failed_stages: Set of already-failed stage names.
        error_mode: Current error handling mode.
        graph: Dependency graph (needed for KEEP_GOING mode).

    Returns:
        True if the stage should be skipped.
    """
    if error_mode == ErrorMode.IGNORE:
        return False

    if error_mode == ErrorMode.FAIL:
        return bool(failed_stages)

    # KEEP_GOING: skip if any transitive dependency has failed
    if graph and failed_stages:
        for failed in failed_stages:
            downstream = get_downstream_stages(graph, failed)
            if stage_name in downstream:
                logger.info(
                    "Skipping stage '%s': depends on failed stage '%s'",
                    stage_name, failed,
                )
                return True

    return False
