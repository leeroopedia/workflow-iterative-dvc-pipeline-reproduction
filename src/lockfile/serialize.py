"""Lockfile serialization: convert stage execution results to lockfile format.

Produces the YAML-serializable dictionary structure written to dvc.lock,
recording content hashes of all dependencies, parameters, and outputs.
"""

import hashlib
import logging
from collections import OrderedDict
from pathlib import Path
from typing import Any, Optional

import yaml

from src.stages.stage import Stage

logger = logging.getLogger(__name__)

DEFAULT_PARAMS_FILE = "params.yaml"


def _file_md5(path: Path) -> Optional[str]:
    """Compute the MD5 hash of a file.

    Args:
        path: Path to the file.

    Returns:
        Hex-encoded MD5, or None if the file does not exist.
    """
    if not path.exists():
        return None
    hasher = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _file_size(path: Path) -> Optional[int]:
    """Get file size in bytes.

    Args:
        path: Path to the file.

    Returns:
        File size, or None if the file does not exist.
    """
    if not path.exists():
        return None
    return path.stat().st_size


def _serialize_deps(deps: list[str], wdir: Path) -> list[dict[str, Any]]:
    """Serialize dependency entries with their content hashes.

    Args:
        deps: List of dependency file paths.
        wdir: Working directory for resolving paths.

    Returns:
        List of serialized dependency entries.
    """
    entries = []
    for dep_path in sorted(deps):
        full_path = wdir / dep_path
        entry: dict[str, Any] = OrderedDict()
        entry["path"] = dep_path
        md5 = _file_md5(full_path)
        if md5:
            entry["md5"] = md5
            size = _file_size(full_path)
            if size is not None:
                entry["size"] = size
        entries.append(entry)
    return entries


def _serialize_params(
    params: dict[str, Optional[list[str]]], wdir: Path
) -> OrderedDict[str, dict[str, Any]]:
    """Serialize parameter entries with their current values.

    Reads each parameter file and extracts the tracked key values.
    Default params file (params.yaml) is listed first.

    Args:
        params: Parameter specifications {file: [keys] or None}.
        wdir: Working directory for resolving paths.

    Returns:
        Ordered dictionary of {file: {key: value}}.
    """
    result: OrderedDict[str, dict[str, Any]] = OrderedDict()

    # Default params file first
    sorted_files = sorted(params.keys())
    if DEFAULT_PARAMS_FILE in sorted_files:
        sorted_files.remove(DEFAULT_PARAMS_FILE)
        sorted_files.insert(0, DEFAULT_PARAMS_FILE)

    for params_file in sorted_files:
        tracked_keys = params[params_file]
        params_path = wdir / params_file

        if not params_path.exists():
            continue

        with open(params_path) as f:
            all_values = yaml.safe_load(f) or {}

        if tracked_keys is None:
            result[params_file] = all_values
        else:
            file_params: dict[str, Any] = {}
            for key in sorted(tracked_keys):
                value = _get_nested(all_values, key)
                if value is not None:
                    file_params[key] = value
            if file_params:
                result[params_file] = file_params

    return result


def _serialize_outs(outs: list[str], wdir: Path) -> list[dict[str, Any]]:
    """Serialize output entries with their content hashes.

    Args:
        outs: List of output file paths.
        wdir: Working directory for resolving paths.

    Returns:
        List of serialized output entries.
    """
    entries = []
    for out_path in sorted(outs):
        full_path = wdir / out_path
        entry: dict[str, Any] = OrderedDict()
        entry["path"] = out_path
        md5 = _file_md5(full_path)
        if md5:
            entry["md5"] = md5
            size = _file_size(full_path)
            if size is not None:
                entry["size"] = size
        entries.append(entry)
    return entries


def to_lockfile_entry(stage: Stage, wdir: Path) -> dict[str, Any]:
    """Serialize a stage's current state to a lockfile entry.

    Captures the command, all dependency hashes, parameter values,
    and output hashes at the current moment.

    Args:
        stage: The stage to serialize.
        wdir: Working directory for resolving file paths.

    Returns:
        Lockfile entry dictionary suitable for YAML serialization.
    """
    entry: dict[str, Any] = OrderedDict()
    entry["cmd"] = stage.cmd

    deps = _serialize_deps(stage.deps, wdir)
    if deps:
        entry["deps"] = deps

    params = _serialize_params(stage.params, wdir)
    if params:
        entry["params"] = dict(params)

    outs = _serialize_outs(stage.all_outs, wdir)
    if outs:
        entry["outs"] = outs

    return entry


def to_lockfile(
    stages: dict[str, Stage], wdir: Path
) -> dict[str, Any]:
    """Serialize multiple stages to complete lockfile content.

    Args:
        stages: Dictionary of stage name to Stage objects.
        wdir: Working directory.

    Returns:
        Complete lockfile dictionary with schema version and stages.
    """
    lock: dict[str, Any] = OrderedDict()
    lock["schema"] = "2.0"
    lock["stages"] = OrderedDict()

    for name in sorted(stages.keys()):
        lock["stages"][name] = to_lockfile_entry(stages[name], wdir)

    return lock


def _get_nested(data: dict, key: str) -> Any:
    """Retrieve a value from a nested dict using dot notation.

    Args:
        data: Source dictionary.
        key: Dot-separated key path.

    Returns:
        The value, or None if not found.
    """
    parts = key.split(".")
    current = data
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current
