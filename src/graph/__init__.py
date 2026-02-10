"""Dependency graph construction and pipeline analysis.

This module builds a directed acyclic graph (DAG) from stage definitions,
validates it for cycles and overlapping outputs, and provides utilities
for extracting subgraphs and connected pipelines.
"""

from src.graph.builder import build_graph, get_pipelines
from src.graph.traversal import (
    get_active_graph,
    get_subgraph,
    plan_repro,
)

__all__ = [
    "build_graph",
    "get_pipelines",
    "get_active_graph",
    "get_subgraph",
    "plan_repro",
]
