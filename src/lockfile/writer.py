"""Lockfile writing: persist pipeline state to dvc.lock.

Updates or creates the dvc.lock file with the current state of executed
stages, preserving entries for stages that were not re-executed.
"""

import logging
from pathlib import Path
from typing import Any

import yaml

from src.lockfile.serialize import to_lockfile_entry
from src.stages.stage import Stage

logger = logging.getLogger(__name__)


def write_lockfile(
    path: str | Path,
    stages: dict[str, Stage],
    wdir: Path,
) -> None:
    """Write a complete lockfile from scratch.

    Args:
        path: Path to write the dvc.lock file.
        stages: All stages to include.
        wdir: Working directory for resolving file paths.
    """
    path = Path(path)
    lock_data: dict[str, Any] = {
        "schema": "2.0",
        "stages": {},
    }

    for name, stage in sorted(stages.items()):
        lock_data["stages"][name] = to_lockfile_entry(stage, wdir)

    with open(path, "w") as f:
        yaml.dump(lock_data, f, default_flow_style=False, sort_keys=False)

    logger.info("Wrote lockfile: %s (%d stages)", path, len(stages))


def update_lockfile(
    path: str | Path,
    executed_stages: dict[str, Stage],
    wdir: Path,
) -> None:
    """Update an existing lockfile with results of executed stages.

    Preserves lock entries for stages that were not re-executed, and
    updates entries for stages that were.

    Args:
        path: Path to the dvc.lock file.
        executed_stages: Stages that were executed and need updating.
        wdir: Working directory for resolving file paths.
    """
    path = Path(path)

    # Load existing lockfile
    existing: dict[str, Any] = {}
    if path.exists():
        with open(path) as f:
            data = yaml.safe_load(f) or {}
            existing = data.get("stages", {})

    # Merge: update executed stages, preserve others
    for name, stage in executed_stages.items():
        existing[name] = to_lockfile_entry(stage, wdir)
        logger.debug("Updated lock entry for stage '%s'", name)

    lock_data: dict[str, Any] = {
        "schema": "2.0",
        "stages": existing,
    }

    with open(path, "w") as f:
        yaml.dump(lock_data, f, default_flow_style=False, sort_keys=False)

    logger.info(
        "Updated lockfile: %s (%d stages updated, %d total)",
        path,
        len(executed_stages),
        len(existing),
    )
