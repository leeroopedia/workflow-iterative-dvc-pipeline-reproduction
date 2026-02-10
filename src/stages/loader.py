"""Stage loading from dvc.yaml definitions and dvc.lock data.

Converts raw dvc.yaml stage dictionaries into Stage objects, optionally
hydrating them with hash data from the lockfile.
"""

import logging
from pathlib import Path
from typing import Any, Optional

from src.stages.stage import PipelineStage, Stage

logger = logging.getLogger(__name__)


class StageLoader:
    """Loads Stage objects from resolved pipeline definitions.

    Combines information from dvc.yaml (stage definition) and dvc.lock
    (last execution state) to produce hydrated Stage objects.

    Args:
        dvcfile_path: Path to the dvc.yaml file.
        wdir: Working directory for stages.
        lock_data: Parsed dvc.lock content (stage name -> lock entry).
    """

    def __init__(
        self,
        dvcfile_path: str = "dvc.yaml",
        wdir: str = ".",
        lock_data: Optional[dict[str, Any]] = None,
    ) -> None:
        self.dvcfile_path = dvcfile_path
        self.wdir = wdir
        self.lock_data = lock_data or {}

    def load_stage(
        self, name: str, stage_data: dict[str, Any]
    ) -> PipelineStage:
        """Load a single pipeline stage from its definition.

        Args:
            name: Stage name.
            stage_data: Resolved stage definition from dvc.yaml.

        Returns:
            Hydrated PipelineStage object.
        """
        # Extract stage fields from definition
        cmd = stage_data.get("cmd")
        wdir = stage_data.get("wdir", self.wdir)
        deps = _extract_paths(stage_data.get("deps", []))
        outs = _extract_paths(stage_data.get("outs", []))
        metrics = _extract_paths(stage_data.get("metrics", []))
        plots = _extract_paths(stage_data.get("plots", []))
        params = _extract_params(stage_data.get("params", []))
        frozen = stage_data.get("frozen", False)
        always_changed = stage_data.get("always_changed", False)
        meta = stage_data.get("meta", {})

        # Check if command has changed vs lockfile
        lock_entry = self.lock_data.get(name, {})
        cmd_changed = bool(lock_entry) and lock_entry.get("cmd") != cmd

        stage = PipelineStage(
            name=name,
            cmd=cmd,
            wdir=wdir,
            deps=deps,
            outs=outs,
            params=params,
            metrics=metrics,
            plots=plots,
            frozen=frozen,
            always_changed=always_changed,
            meta=meta,
            md5=lock_entry.get("md5"),
            dvcfile_path=self.dvcfile_path,
            cmd_changed=cmd_changed,
        )

        # Hydrate with lockfile hash data
        if lock_entry:
            self._fill_from_lock(stage, lock_entry)

        logger.debug("Loaded stage '%s': cmd=%r, %d deps, %d outs", name, cmd, len(deps), len(outs))
        return stage

    def load_all(
        self, definitions: dict[str, dict[str, Any]]
    ) -> dict[str, PipelineStage]:
        """Load all stages from resolved definitions.

        Args:
            definitions: Dictionary mapping stage names to definitions.

        Returns:
            Dictionary mapping stage names to PipelineStage objects.
        """
        stages: dict[str, PipelineStage] = {}
        for name, definition in definitions.items():
            stages[name] = self.load_stage(name, definition)
        logger.info("Loaded %d pipeline stages", len(stages))
        return stages

    def _fill_from_lock(self, stage: PipelineStage, lock_entry: dict[str, Any]) -> None:
        """Populate stage with hash information from the lockfile.

        This hydrates dependencies and outputs with their last-known content
        hashes, enabling change detection.

        Args:
            stage: The stage to hydrate.
            lock_entry: Lockfile data for this stage.
        """
        stage.meta["lock_deps"] = lock_entry.get("deps", [])
        stage.meta["lock_outs"] = lock_entry.get("outs", [])
        stage.meta["lock_params"] = lock_entry.get("params", {})

        logger.debug(
            "Filled lock data for '%s': %d deps, %d outs",
            stage.name,
            len(stage.meta.get("lock_deps", [])),
            len(stage.meta.get("lock_outs", [])),
        )


def _extract_paths(items: list[Any]) -> list[str]:
    """Extract file paths from a dvc.yaml deps/outs list.

    Items can be plain strings or dicts with a single key (the path)
    and flags as the value.

    Args:
        items: List of path strings or {path: flags} dicts.

    Returns:
        List of path strings.
    """
    paths: list[str] = []
    for item in items:
        if isinstance(item, str):
            paths.append(item)
        elif isinstance(item, dict):
            paths.extend(item.keys())
    return paths


def _extract_params(items: list[Any]) -> dict[str, Optional[list[str]]]:
    """Extract parameter dependencies from a dvc.yaml params list.

    Items can be:
    - Plain string: specific param key from default params file
    - Dict {file: [keys]}: specific keys from a named file
    - Dict {file: None}: all keys from a named file

    Args:
        items: List of param specifications.

    Returns:
        Dictionary mapping param file to list of tracked keys (or None for all).
    """
    params: dict[str, Optional[list[str]]] = {}
    default_keys: list[str] = []

    for item in items:
        if isinstance(item, str):
            default_keys.append(item)
        elif isinstance(item, dict):
            for file_path, keys in item.items():
                if isinstance(keys, list):
                    params[file_path] = keys
                else:
                    params[file_path] = None

    if default_keys:
        params.setdefault("params.yaml", [])
        if params["params.yaml"] is not None:
            params["params.yaml"] = (params.get("params.yaml") or []) + default_keys

    return params
