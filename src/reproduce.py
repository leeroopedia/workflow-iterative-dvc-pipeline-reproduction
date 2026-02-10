"""Pipeline reproduction engine: the core orchestration module.

Ties together pipeline loading, graph construction, execution planning,
freshness checking, stage execution, and lockfile updating into a single
cohesive workflow. This is the main entry point for programmatic use.
"""

import logging
from pathlib import Path
from typing import Any, Optional

from src.parsing.resolver import DataResolver, load_pipeline_file
from src.graph.builder import build_graph
from src.graph.traversal import plan_repro
from src.lockfile.reader import load_lockfile
from src.lockfile.writer import update_lockfile
from src.stages.freshness import check_stage_freshness
from src.stages.loader import StageLoader
from src.stages.runner import StageCmdFailedError, run_stage
from src.stages.stage import Stage
from src.utils.errors import ErrorMode, should_skip_stage

logger = logging.getLogger(__name__)


def reproduce(
    pipeline_file: str = "dvc.yaml",
    lockfile: str = "dvc.lock",
    wdir: str = ".",
    targets: Optional[list[str]] = None,
    force: bool = False,
    dry: bool = False,
    single_item: bool = False,
    pipeline: bool = False,
    downstream: bool = False,
    force_downstream: bool = False,
    allow_missing: bool = False,
    on_error: str = "fail",
) -> list[str]:
    """Reproduce a DVC pipeline by executing stale stages in dependency order.

    This is the main entry point that orchestrates the full reproduction
    workflow through six steps:

    1. Load pipeline definition from dvc.yaml
    2. Build dependency graph
    3. Plan execution order
    4. Check stage freshness
    5. Execute stale stages
    6. Update lockfile

    Args:
        pipeline_file: Path to dvc.yaml.
        lockfile: Path to dvc.lock.
        wdir: Working directory.
        targets: Specific stages to reproduce. None means all.
        force: Force re-execution of all targeted stages.
        dry: Print execution plan without running commands.
        single_item: Run only the named stage, skip graph traversal.
        pipeline: Include entire pipeline containing targets.
        downstream: Include downstream stages of targets.
        force_downstream: Force re-execution of all downstream stages.
        allow_missing: Do not treat missing outputs as changes.
        on_error: Error handling mode ("fail", "keep-going", "ignore").

    Returns:
        List of stage names that were executed.

    Raises:
        FileNotFoundError: If the pipeline file does not exist.
        StageCmdFailedError: If a stage command fails (in "fail" mode).
    """
    wdir_path = Path(wdir).resolve()
    pipeline_path = wdir_path / pipeline_file
    lockfile_path = wdir_path / lockfile
    error_mode = ErrorMode(on_error)

    # ---- Step 1: Load Pipeline Definition ----
    logger.info("Step 1: Loading pipeline definition from %s", pipeline_path)
    raw_data = load_pipeline_file(pipeline_path)
    lock_data = load_lockfile(lockfile_path)
    resolver = DataResolver(wdir_path, raw_data)
    definitions = resolver.resolve_all()

    loader = StageLoader(
        dvcfile_path=pipeline_file,
        wdir=str(wdir_path),
        lock_data=lock_data,
    )
    stages = loader.load_all(definitions)
    logger.info("Loaded %d stages", len(stages))

    # ---- Step 2: Build Dependency Graph ----
    logger.info("Step 2: Building dependency graph")
    graph = build_graph(stages)

    # ---- Step 3: Plan Execution Order ----
    logger.info("Step 3: Planning execution order")
    if single_item and targets:
        execution_plan = targets
        logger.info("Single-item mode: %s", targets)
    else:
        execution_plan = plan_repro(
            graph,
            stages=targets,
            pipeline=pipeline,
            downstream=downstream,
        )

    if not execution_plan:
        logger.info("No stages to reproduce")
        return []

    logger.info("Execution plan (%d stages): %s", len(execution_plan), " -> ".join(execution_plan))

    # ---- Step 4 & 5: Check Freshness and Execute ----
    logger.info("Steps 4-5: Checking freshness and executing stages")
    executed_stages: dict[str, Stage] = {}
    failed_stages: set[str] = set()
    force_state: dict[str, bool] = {}

    for stage_name in execution_plan:
        if stage_name not in stages:
            logger.warning("Stage '%s' not found, skipping", stage_name)
            continue

        stage = stages[stage_name]

        # Check if stage should be skipped due to upstream failures
        if should_skip_stage(stage_name, failed_stages, error_mode, graph):
            if error_mode == ErrorMode.FAIL:
                break
            continue

        # Determine effective force flag
        effective_force = force or force_state.get(stage_name, False)

        # Check freshness
        is_stale = check_stage_freshness(
            stage, wdir_path, force=effective_force, allow_missing=allow_missing
        )

        if not is_stale:
            logger.info("Stage '%s' is up to date, skipping", stage_name)
            continue

        # Execute stage
        try:
            run_stage(stage, wdir_path, dry=dry)
            executed_stages[stage_name] = stage

            # Propagate force to downstream stages if requested
            if force_downstream and not dry:
                _propagate_force(graph, stage_name, force_state)

        except StageCmdFailedError as exc:
            failed_stages.add(stage_name)
            logger.error("Stage '%s' failed: %s", stage_name, exc)

            if error_mode == ErrorMode.FAIL:
                raise
            elif error_mode == ErrorMode.KEEP_GOING:
                logger.warning("Continuing with independent stages (--keep-going)")
            else:
                logger.warning("Ignoring error and continuing (--ignore-errors)")

    # ---- Step 6: Update Lockfile ----
    if executed_stages and not dry:
        logger.info("Step 6: Updating lockfile")
        update_lockfile(lockfile_path, executed_stages, wdir_path)
        logger.info("Updated %d stage(s) in lockfile", len(executed_stages))
    elif dry:
        logger.info("Step 6: [DRY RUN] Lockfile would be updated for %d stage(s)", len(executed_stages))

    # Summary
    if not executed_stages:
        logger.info("Pipeline is up to date. Nothing to reproduce.")
    else:
        executed_names = list(executed_stages.keys())
        logger.info("Reproduced %d stage(s): %s", len(executed_names), ", ".join(executed_names))
        if failed_stages:
            logger.warning("Failed stages: %s", ", ".join(sorted(failed_stages)))

    return list(executed_stages.keys())


def _propagate_force(
    graph: "nx.DiGraph", stage_name: str, force_state: dict[str, bool]
) -> None:
    """Mark all downstream stages for forced re-execution.

    Args:
        graph: The dependency graph.
        stage_name: Name of the stage whose downstream should be forced.
        force_state: Mutable dict tracking which stages are forced.
    """
    import networkx as nx

    reversed_graph = graph.reverse()
    if stage_name not in reversed_graph:
        return

    for downstream in nx.dfs_postorder_nodes(reversed_graph, stage_name):
        if downstream != stage_name:
            force_state[downstream] = True
            logger.debug("Force-downstream: '%s' will be re-executed", downstream)
