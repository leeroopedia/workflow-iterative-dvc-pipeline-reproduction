#!/usr/bin/env python3
"""Inspect a DVC pipeline: view stages, dependencies, and execution plan.

Provides read-only analysis of a dvc.yaml pipeline without executing
any stages. Useful for understanding pipeline structure, checking the
dependency graph, and previewing the execution order.

Usage:
    python scripts/inspect_pipeline.py
    python scripts/inspect_pipeline.py --graph
    python scripts/inspect_pipeline.py --plan train
    python scripts/inspect_pipeline.py --freshness
    python scripts/inspect_pipeline.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.resolver import DataResolver, load_pipeline_file
from src.graph.builder import build_graph, get_pipelines
from src.graph.traversal import plan_repro
from src.lockfile.reader import load_lockfile
from src.stages.freshness import check_stage_freshness
from src.stages.loader import StageLoader

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def show_stages(stages: dict, verbose: bool = False) -> None:
    """Display all pipeline stages."""
    print(f"\nPipeline Stages ({len(stages)}):")
    print("-" * 60)
    for name, stage in sorted(stages.items()):
        flags = []
        if stage.frozen:
            flags.append("frozen")
        if stage.always_changed:
            flags.append("always-changed")
        if stage.is_data_source:
            flags.append("data-source")

        flag_str = f" [{', '.join(flags)}]" if flags else ""
        print(f"  {name}{flag_str}")

        if verbose:
            if stage.cmd:
                print(f"    cmd: {stage.cmd}")
            if stage.deps:
                print(f"    deps: {', '.join(stage.deps)}")
            if stage.outs:
                print(f"    outs: {', '.join(stage.outs)}")
            if stage.params:
                for pf, keys in stage.params.items():
                    key_str = ", ".join(keys) if keys else "(all)"
                    print(f"    params [{pf}]: {key_str}")
            if stage.metrics:
                print(f"    metrics: {', '.join(stage.metrics)}")
            print()


def show_graph(stages: dict) -> None:
    """Display the dependency graph as text."""
    graph = build_graph(stages)
    pipelines = get_pipelines(graph)

    print(f"\nDependency Graph ({graph.number_of_nodes()} stages, {graph.number_of_edges()} edges):")
    print("-" * 60)

    for i, pipeline in enumerate(pipelines):
        print(f"\n  Pipeline {i + 1} ({pipeline.number_of_nodes()} stages):")
        for node in pipeline.nodes:
            deps = list(pipeline.successors(node))
            if deps:
                print(f"    {node} -> {', '.join(deps)}")
            else:
                print(f"    {node} (no dependencies)")


def show_plan(stages: dict, targets: list[str] | None) -> None:
    """Display the planned execution order."""
    graph = build_graph(stages)
    plan = plan_repro(graph, stages=targets)

    print(f"\nExecution Plan ({len(plan)} stages):")
    print("-" * 60)
    for i, name in enumerate(plan, 1):
        print(f"  {i}. {name}")


def show_freshness(stages: dict, wdir: Path) -> None:
    """Display the freshness status of each stage."""
    print(f"\nStage Freshness:")
    print("-" * 60)
    for name, stage in sorted(stages.items()):
        is_stale = check_stage_freshness(stage, wdir)
        status = "STALE" if is_stale else "UP TO DATE"
        print(f"  {name}: {status}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--file", default="dvc.yaml",
        help="Path to pipeline file (default: dvc.yaml)",
    )
    parser.add_argument(
        "--lockfile", default="dvc.lock",
        help="Path to lockfile (default: dvc.lock)",
    )
    parser.add_argument(
        "-C", "--directory", default=".",
        help="Working directory (default: current directory)",
    )

    # Display modes
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--stages", action="store_true", default=True,
        help="Show all stages (default)",
    )
    mode.add_argument(
        "--graph", action="store_true",
        help="Show dependency graph",
    )
    mode.add_argument(
        "--plan", nargs="*", metavar="TARGET",
        help="Show execution plan (optionally for specific targets)",
    )
    mode.add_argument(
        "--freshness", action="store_true",
        help="Show freshness status of each stage",
    )

    parser.add_argument(
        "-v", "--verbose", action="store_true",
        help="Show detailed stage information",
    )

    args = parser.parse_args()

    wdir = Path(args.directory).resolve()
    pipeline_path = wdir / args.file
    lockfile_path = wdir / args.lockfile

    try:
        raw_data = load_pipeline_file(pipeline_path)
        lock_data = load_lockfile(lockfile_path)

        resolver = DataResolver(wdir, raw_data)
        definitions = resolver.resolve_all()

        loader = StageLoader(
            dvcfile_path=args.file, wdir=str(wdir), lock_data=lock_data
        )
        stages = loader.load_all(definitions)

        if args.graph:
            show_graph(stages)
        elif args.plan is not None:
            targets = args.plan if args.plan else None
            show_plan(stages, targets)
        elif args.freshness:
            show_freshness(stages, wdir)
        else:
            show_stages(stages, verbose=args.verbose)

        return 0

    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
