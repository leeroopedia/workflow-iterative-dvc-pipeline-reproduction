"""Tests for dependency graph construction and traversal."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.graph.builder import build_graph, CyclicGraphError, OverlappingOutputError
from src.graph.traversal import plan_repro, get_active_graph
from src.stages.stage import Stage


def _make_stages():
    """Create a simple prepare -> train -> evaluate pipeline."""
    return {
        "prepare": Stage(
            name="prepare",
            cmd="python prepare.py",
            deps=["raw.csv"],
            outs=["prepared.csv"],
        ),
        "train": Stage(
            name="train",
            cmd="python train.py",
            deps=["prepared.csv"],
            outs=["model.pkl"],
        ),
        "evaluate": Stage(
            name="evaluate",
            cmd="python evaluate.py",
            deps=["model.pkl"],
            outs=["metrics.json"],
        ),
    }


def test_build_graph():
    stages = _make_stages()
    graph = build_graph(stages)
    assert graph.number_of_nodes() == 3
    assert graph.number_of_edges() == 2
    assert graph.has_edge("train", "prepare")
    assert graph.has_edge("evaluate", "train")


def test_plan_repro_full():
    stages = _make_stages()
    graph = build_graph(stages)
    plan = plan_repro(graph)
    # Dependencies must come before dependents
    assert plan.index("prepare") < plan.index("train")
    assert plan.index("train") < plan.index("evaluate")


def test_plan_repro_target():
    stages = _make_stages()
    graph = build_graph(stages)
    plan = plan_repro(graph, stages=["train"])
    assert "prepare" in plan
    assert "train" in plan
    assert "evaluate" not in plan


def test_frozen_stage():
    stages = _make_stages()
    stages["prepare"].frozen = True
    graph = build_graph(stages)
    active = get_active_graph(graph)
    # Frozen stage should have no incoming edges
    assert len(list(active.in_edges("prepare"))) == 0


def test_cyclic_graph_detected():
    stages = {
        "a": Stage(name="a", cmd="echo a", deps=["b_out"], outs=["a_out"]),
        "b": Stage(name="b", cmd="echo b", deps=["a_out"], outs=["b_out"]),
    }
    try:
        build_graph(stages)
        assert False, "Should have raised CyclicGraphError"
    except CyclicGraphError:
        pass


def test_overlapping_outputs():
    stages = {
        "a": Stage(name="a", cmd="echo a", outs=["shared.txt"]),
        "b": Stage(name="b", cmd="echo b", outs=["shared.txt"]),
    }
    try:
        build_graph(stages)
        assert False, "Should have raised OverlappingOutputError"
    except OverlappingOutputError:
        pass


if __name__ == "__main__":
    test_build_graph()
    test_plan_repro_full()
    test_plan_repro_target()
    test_frozen_stage()
    test_cyclic_graph_detected()
    test_overlapping_outputs()
    print("All graph tests passed!")
