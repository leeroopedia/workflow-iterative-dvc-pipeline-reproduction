"""Lockfile reading and parsing.

Reads dvc.lock files containing the recorded state of each pipeline stage
from its last successful execution, including content hashes of all
dependencies and outputs.
"""

import logging
from pathlib import Path
from typing import Any, Optional

import yaml

logger = logging.getLogger(__name__)

LOCK_FILE = "dvc.lock"
LOCK_SCHEMA_VERSION = "2.0"


def load_lockfile(path: str | Path) -> dict[str, Any]:
    """Load and parse a dvc.lock file.

    The lockfile contains the schema version and a stages section mapping
    stage names to their recorded dependency/output hashes.

    Args:
        path: Path to the dvc.lock file.

    Returns:
        Dictionary mapping stage names to their lock entries.
        Returns empty dict if the file does not exist.

    Examples:
        >>> lock_data = load_lockfile("dvc.lock")
        >>> lock_data["train"]["cmd"]
        'python train.py'
    """
    path = Path(path)

    if not path.exists():
        logger.debug("No lockfile found at %s", path)
        return {}

    with open(path) as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        logger.warning("Invalid lockfile format at %s", path)
        return {}

    version = data.get("schema", "1.0")
    stages = data.get("stages", {})

    logger.info("Loaded lockfile %s (schema %s): %d stages", path, version, len(stages))
    return stages


def get_lock_entry(lock_data: dict[str, Any], stage_name: str) -> Optional[dict[str, Any]]:
    """Retrieve the lockfile entry for a specific stage.

    Args:
        lock_data: Parsed lockfile data.
        stage_name: Name of the stage.

    Returns:
        Lock entry dictionary, or None if not found.
    """
    return lock_data.get(stage_name)
