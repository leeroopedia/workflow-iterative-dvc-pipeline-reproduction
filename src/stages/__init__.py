"""Stage management: definition, loading, execution, and serialization.

This module contains the core Stage abstraction representing a single pipeline
step, along with utilities for loading stages from dvc.yaml, executing their
commands via subprocess, and checking whether stages are fresh or stale.
"""

from src.stages.stage import Stage, PipelineStage
from src.stages.loader import StageLoader
from src.stages.runner import run_stage, cmd_run
from src.stages.freshness import check_stage_freshness

__all__ = [
    "Stage",
    "PipelineStage",
    "StageLoader",
    "run_stage",
    "cmd_run",
    "check_stage_freshness",
]
