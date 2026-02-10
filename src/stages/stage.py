"""Core Stage and PipelineStage data classes.

A Stage represents a single step in a DVC pipeline, with a command to execute,
input dependencies, output artifacts, and optional parameter/metric declarations.
"""

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class Stage:
    """A single pipeline stage.

    Attributes:
        name: Unique stage identifier.
        cmd: Shell command to execute.
        wdir: Working directory for command execution.
        deps: List of input dependency file paths.
        outs: List of output artifact file paths.
        params: Parameter dependencies as {file: [keys]} or {file: None} for all.
        metrics: List of output paths designated as metrics.
        plots: List of output paths designated as plots.
        frozen: If True, stage is never re-executed.
        always_changed: If True, stage is always considered stale.
        meta: Arbitrary metadata dictionary.
        md5: Hash of the stage definition for change detection.
    """

    name: str
    cmd: Optional[str] = None
    wdir: str = "."
    deps: list[str] = field(default_factory=list)
    outs: list[str] = field(default_factory=list)
    params: dict[str, Optional[list[str]]] = field(default_factory=dict)
    metrics: list[str] = field(default_factory=list)
    plots: list[str] = field(default_factory=list)
    frozen: bool = False
    always_changed: bool = False
    meta: dict[str, Any] = field(default_factory=dict)
    md5: Optional[str] = None

    @property
    def is_data_source(self) -> bool:
        """True if this stage has no command (created by ``dvc add``)."""
        return self.cmd is None

    @property
    def is_callback(self) -> bool:
        """True if this stage has a command but no tracked deps or outs."""
        return self.cmd is not None and not self.deps and not self.outs

    @property
    def all_outs(self) -> list[str]:
        """All output paths including metrics and plots."""
        seen: set[str] = set()
        result: list[str] = []
        for path in self.outs + self.metrics + self.plots:
            if path not in seen:
                seen.add(path)
                result.append(path)
        return result

    def compute_md5(self) -> str:
        """Compute an MD5 hash of the stage definition.

        The hash covers the command, dependencies, outputs, and parameters,
        allowing detection of changes to the stage definition itself.

        Returns:
            Hex-encoded MD5 digest.
        """
        content = json.dumps(
            {
                "cmd": self.cmd,
                "deps": sorted(self.deps),
                "outs": sorted(self.all_outs),
                "params": {k: sorted(v) if v else v for k, v in sorted(self.params.items())},
                "wdir": self.wdir,
            },
            sort_keys=True,
        )
        return hashlib.md5(content.encode()).hexdigest()

    def changed_stage(self) -> bool:
        """Check if the stage definition itself has changed since last lock.

        Returns:
            True if the stage definition MD5 differs from the stored value.
        """
        current = self.compute_md5()
        changed = self.md5 is not None and self.md5 != current
        if changed:
            logger.info("Stage '%s': definition changed", self.name)
        return changed

    def __str__(self) -> str:
        return f"Stage({self.name})"

    def __repr__(self) -> str:
        return f"Stage(name={self.name!r}, cmd={self.cmd!r}, deps={self.deps}, outs={self.outs})"

    def __hash__(self) -> int:
        return hash(self.name)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Stage):
            return self.name == other.name
        return NotImplemented


@dataclass
class PipelineStage(Stage):
    """A stage loaded from a dvc.yaml pipeline file.

    Extends Stage with pipeline-specific attributes like the source dvc.yaml
    path and whether the command has changed relative to the lockfile.
    """

    dvcfile_path: Optional[str] = None
    cmd_changed: bool = False

    @property
    def addressing(self) -> str:
        """Human-readable stage identifier including the source file.

        Returns:
            String like "dvc.yaml:train" for pipeline stages.
        """
        if self.dvcfile_path:
            return f"{self.dvcfile_path}:{self.name}"
        return self.name

    def changed_stage(self) -> bool:
        """Check if the stage command has changed.

        For pipeline stages, this checks the cmd_changed flag set during
        loading (by comparing dvc.yaml cmd against dvc.lock cmd).

        Returns:
            True if the command has been modified.
        """
        if self.cmd_changed:
            logger.info("Stage '%s': command changed", self.addressing)
        return self.cmd_changed
