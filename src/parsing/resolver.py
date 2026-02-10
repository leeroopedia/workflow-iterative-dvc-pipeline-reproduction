"""Pipeline definition resolver for dvc.yaml files.

Reads dvc.yaml, resolves variable interpolations from params files, and expands
foreach/matrix constructs into concrete stage definitions.
"""

import itertools
import logging
from pathlib import Path
from typing import Any, Optional

import yaml

from src.parsing.interpolate import resolve_variables

logger = logging.getLogger(__name__)


def load_pipeline_file(path: str | Path) -> dict[str, Any]:
    """Load and parse a dvc.yaml pipeline file.

    Args:
        path: Path to the dvc.yaml file.

    Returns:
        Parsed YAML content as a dictionary.

    Raises:
        FileNotFoundError: If the file does not exist.
        yaml.YAMLError: If the file contains invalid YAML.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Pipeline file not found: {path}")

    with open(path) as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Expected dict at top level of {path}, got {type(data).__name__}")

    return data


def _load_params(wdir: Path, params_files: list[str] | None = None) -> dict[str, Any]:
    """Load parameter values from params files.

    Args:
        wdir: Working directory to resolve relative paths.
        params_files: List of parameter file paths. Defaults to ["params.yaml"].

    Returns:
        Merged parameter dictionary.
    """
    if params_files is None:
        params_files = ["params.yaml"]

    context: dict[str, Any] = {}
    for pf in params_files:
        params_path = wdir / pf
        if params_path.exists():
            with open(params_path) as f:
                data = yaml.safe_load(f)
                if isinstance(data, dict):
                    context.update(data)
                    logger.debug("Loaded params from %s: %d keys", pf, len(data))
        else:
            logger.debug("Params file not found (skipping): %s", params_path)

    return context


class DataResolver:
    """Resolves dvc.yaml stage definitions with variable interpolation.

    Handles three definition types:
    - Simple stages: Direct definition with optional ${var} interpolation.
    - Foreach stages: Expand a template over a list/dict of items.
    - Matrix stages: Expand a template over the cartesian product of dimensions.

    Args:
        wdir: Working directory for the pipeline.
        data: Parsed dvc.yaml content.
        params_context: Optional pre-loaded parameter context.

    Examples:
        >>> resolver = DataResolver(Path("."), load_pipeline_file("dvc.yaml"))
        >>> for name, definition in resolver.resolve_all():
        ...     print(f"Stage: {name}")
    """

    def __init__(
        self,
        wdir: Path,
        data: dict[str, Any],
        params_context: Optional[dict[str, Any]] = None,
    ) -> None:
        self.wdir = Path(wdir)
        self.raw_data = data
        self.context = params_context or _load_params(self.wdir)
        self._stages_data = data.get("stages", {})

    def get_stage_names(self) -> list[str]:
        """Return all resolved stage names, including expanded foreach/matrix names.

        Returns:
            Sorted list of stage names.
        """
        names: list[str] = []
        for name, definition in self._stages_data.items():
            if "foreach" in definition:
                names.extend(self._foreach_names(name, definition))
            elif "matrix" in definition:
                names.extend(self._matrix_names(name, definition))
            else:
                names.append(name)
        return sorted(names)

    def resolve_one(self, name: str) -> dict[str, Any]:
        """Resolve a single stage definition by name.

        Args:
            name: Stage name (may be a generated name like "train@model1").

        Returns:
            Resolved stage definition dictionary.

        Raises:
            KeyError: If the stage name is not found.
        """
        # Check for generated names (foreach/matrix)
        for base_name, definition in self._stages_data.items():
            if "foreach" in definition:
                generated = self._resolve_foreach(base_name, definition)
                if name in generated:
                    return generated[name]
            elif "matrix" in definition:
                generated = self._resolve_matrix(base_name, definition)
                if name in generated:
                    return generated[name]
            elif base_name == name:
                return self._resolve_stage(definition)

        raise KeyError(f"Stage '{name}' not found in pipeline definition")

    def resolve_all(self) -> dict[str, dict[str, Any]]:
        """Resolve all stage definitions.

        Returns:
            Dictionary mapping stage names to resolved definitions.
        """
        result: dict[str, dict[str, Any]] = {}

        for name, definition in self._stages_data.items():
            if "foreach" in definition:
                result.update(self._resolve_foreach(name, definition))
            elif "matrix" in definition:
                result.update(self._resolve_matrix(name, definition))
            else:
                result[name] = self._resolve_stage(definition)

        logger.info("Resolved %d stages from pipeline definition", len(result))
        return result

    def _resolve_stage(self, definition: dict[str, Any]) -> dict[str, Any]:
        """Resolve variable interpolations in a stage definition."""
        return resolve_variables(definition, self.context)

    def _foreach_names(self, base_name: str, definition: dict[str, Any]) -> list[str]:
        """Generate stage names for a foreach definition."""
        foreach_data = resolve_variables(definition["foreach"], self.context)
        if isinstance(foreach_data, list):
            return [f"{base_name}@{item}" for item in foreach_data]
        elif isinstance(foreach_data, dict):
            return [f"{base_name}@{key}" for key in foreach_data]
        raise ValueError(f"foreach must be a list or dict, got {type(foreach_data).__name__}")

    def _resolve_foreach(
        self, base_name: str, definition: dict[str, Any]
    ) -> dict[str, dict[str, Any]]:
        """Expand a foreach definition into concrete stages.

        Foreach supports iterating over a list (item = element) or a dict
        (key = dict key, item = dict value).
        """
        foreach_data = resolve_variables(definition["foreach"], self.context)
        template = definition.get("do", {})
        result: dict[str, dict[str, Any]] = {}

        if isinstance(foreach_data, list):
            for item in foreach_data:
                stage_name = f"{base_name}@{item}"
                ctx = {**self.context, "item": item}
                result[stage_name] = resolve_variables(template, ctx)
        elif isinstance(foreach_data, dict):
            for key, value in foreach_data.items():
                stage_name = f"{base_name}@{key}"
                ctx = {**self.context, "key": key, "item": value}
                result[stage_name] = resolve_variables(template, ctx)
        else:
            raise ValueError(
                f"foreach in stage '{base_name}' must be list or dict, "
                f"got {type(foreach_data).__name__}"
            )

        logger.debug("Expanded foreach '%s' into %d stages", base_name, len(result))
        return result

    def _matrix_names(self, base_name: str, definition: dict[str, Any]) -> list[str]:
        """Generate stage names for a matrix definition."""
        matrix_data = resolve_variables(definition["matrix"], self.context)
        if not isinstance(matrix_data, dict):
            raise ValueError(f"matrix must be a dict, got {type(matrix_data).__name__}")

        keys = sorted(matrix_data.keys())
        combos = list(itertools.product(*(matrix_data[k] for k in keys)))
        return [f"{base_name}@{'-'.join(str(v) for v in combo)}" for combo in combos]

    def _resolve_matrix(
        self, base_name: str, definition: dict[str, Any]
    ) -> dict[str, dict[str, Any]]:
        """Expand a matrix definition into concrete stages via cartesian product."""
        matrix_data = resolve_variables(definition["matrix"], self.context)
        if not isinstance(matrix_data, dict):
            raise ValueError(
                f"matrix in stage '{base_name}' must be a dict, "
                f"got {type(matrix_data).__name__}"
            )

        template = definition.get("do", definition.copy())
        template.pop("matrix", None)
        keys = sorted(matrix_data.keys())
        result: dict[str, dict[str, Any]] = {}

        for combo in itertools.product(*(matrix_data[k] for k in keys)):
            combo_dict = dict(zip(keys, combo))
            stage_name = f"{base_name}@{'-'.join(str(v) for v in combo)}"
            ctx = {**self.context, "item": combo_dict}
            result[stage_name] = resolve_variables(template, ctx)

        logger.debug("Expanded matrix '%s' into %d stages", base_name, len(result))
        return result
