"""Stage freshness checking via content-hash comparison.

Determines whether a stage needs re-execution by comparing current file
hashes against the values recorded in dvc.lock. A stage is stale if any
dependency has changed, any output is missing, or the stage definition
itself has been modified.
"""

import hashlib
import logging
from pathlib import Path
from typing import Optional

import yaml

from src.stages.stage import Stage

logger = logging.getLogger(__name__)


def _file_md5(path: Path) -> Optional[str]:
    """Compute the MD5 hash of a file's contents.

    Args:
        path: Path to the file.

    Returns:
        Hex-encoded MD5 digest, or None if the file does not exist.
    """
    if not path.exists():
        return None

    hasher = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _check_deps_changed(stage: Stage, wdir: Path) -> bool:
    """Check if any dependency file has changed since the last run.

    Compares current file hashes against those recorded in the lockfile
    metadata. Missing dependencies are always considered changed.

    Args:
        stage: The stage to check.
        wdir: Base working directory for resolving relative paths.

    Returns:
        True if any dependency has changed.
    """
    if stage.frozen:
        logger.debug("Stage '%s' is frozen, skipping dep check", stage.name)
        return False

    lock_deps = stage.meta.get("lock_deps", [])
    lock_dep_map = {d["path"]: d.get("md5") or d.get("hash") for d in lock_deps if isinstance(d, dict)}

    for dep_path in stage.deps:
        full_path = wdir / dep_path
        current_hash = _file_md5(full_path)

        if current_hash is None:
            logger.info("Stage '%s': dependency missing: %s", stage.name, dep_path)
            return True

        locked_hash = lock_dep_map.get(dep_path)
        if locked_hash is None:
            # New dependency not in lockfile
            logger.info("Stage '%s': new dependency: %s", stage.name, dep_path)
            return True

        if current_hash != locked_hash:
            logger.info(
                "Stage '%s': dependency changed: %s (%s -> %s)",
                stage.name, dep_path, locked_hash[:8], current_hash[:8],
            )
            return True

    return False


def _check_params_changed(stage: Stage, wdir: Path) -> bool:
    """Check if any tracked parameter value has changed.

    Reads parameter files and compares specific key values against
    those recorded in the lockfile.

    Args:
        stage: The stage to check.
        wdir: Base working directory for resolving relative paths.

    Returns:
        True if any tracked parameter has changed.
    """
    lock_params = stage.meta.get("lock_params", {})

    for params_file, tracked_keys in stage.params.items():
        params_path = wdir / params_file
        if not params_path.exists():
            if params_file in lock_params:
                logger.info("Stage '%s': params file missing: %s", stage.name, params_file)
                return True
            continue

        with open(params_path) as f:
            current_values = yaml.safe_load(f) or {}

        locked_values = lock_params.get(params_file, {})

        if tracked_keys is None:
            # Track all keys
            if current_values != locked_values:
                logger.info("Stage '%s': params changed in %s", stage.name, params_file)
                return True
        else:
            for key in tracked_keys:
                current_val = _get_nested(current_values, key)
                locked_val = _get_nested(locked_values, key)
                if current_val != locked_val:
                    logger.info(
                        "Stage '%s': param '%s' changed in %s: %r -> %r",
                        stage.name, key, params_file, locked_val, current_val,
                    )
                    return True

    return False


def _check_outs_changed(stage: Stage, wdir: Path) -> bool:
    """Check if any output file is missing or has changed.

    Args:
        stage: The stage to check.
        wdir: Base working directory for resolving relative paths.

    Returns:
        True if any output is missing or its hash differs from the lockfile.
    """
    lock_outs = stage.meta.get("lock_outs", [])
    lock_out_map = {o["path"]: o.get("md5") or o.get("hash") for o in lock_outs if isinstance(o, dict)}

    for out_path in stage.all_outs:
        full_path = wdir / out_path
        current_hash = _file_md5(full_path)

        if current_hash is None:
            logger.info("Stage '%s': output missing: %s", stage.name, out_path)
            return True

        locked_hash = lock_out_map.get(out_path)
        if locked_hash and current_hash != locked_hash:
            logger.info(
                "Stage '%s': output changed: %s (%s -> %s)",
                stage.name, out_path, locked_hash[:8], current_hash[:8],
            )
            return True

    return False


def check_stage_freshness(
    stage: Stage,
    wdir: Path,
    force: bool = False,
    allow_missing: bool = False,
) -> bool:
    """Determine whether a stage needs re-execution.

    A stage is stale (returns True) if:
    - ``force`` is True
    - ``always_changed`` is set on the stage
    - The stage definition has changed
    - Any dependency file has changed
    - Any tracked parameter value has changed
    - Any output file is missing or changed

    A frozen stage always returns False (never re-executed).

    Args:
        stage: The stage to check.
        wdir: Base working directory for resolving relative paths.
        force: Force re-execution regardless of freshness.
        allow_missing: Do not treat missing outputs as changes.

    Returns:
        True if the stage needs re-execution (is stale).
    """
    if stage.frozen:
        logger.info("Stage '%s' is frozen, skipping", stage.name)
        return False

    if force:
        logger.info("Stage '%s': forced re-execution", stage.name)
        return True

    if stage.always_changed:
        logger.info("Stage '%s': always_changed flag set", stage.name)
        return True

    if stage.changed_stage():
        return True

    if _check_deps_changed(stage, wdir):
        return True

    if _check_params_changed(stage, wdir):
        return True

    if not allow_missing and _check_outs_changed(stage, wdir):
        return True

    logger.info("Stage '%s' is up to date", stage.name)
    return False


def _get_nested(data: dict, key: str) -> object:
    """Retrieve a value from a nested dict using dot-separated key.

    Args:
        data: Source dictionary.
        key: Dot-separated key path.

    Returns:
        The value at the key path, or None if not found.
    """
    parts = key.split(".")
    current = data
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current
