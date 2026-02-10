"""String interpolation engine for dvc.yaml variable expansion.

Supports ${var} syntax for substituting values from a context dictionary,
including nested key access with dot notation (e.g., ${train.lr}).
"""

import re
import logging
from typing import Any

logger = logging.getLogger(__name__)

INTERPOLATION_PATTERN = re.compile(r"\$\{(.+?)\}")


def _resolve_nested_key(context: dict[str, Any], key: str) -> Any:
    """Resolve a dot-separated key against a nested dictionary.

    Args:
        context: Variable context dictionary.
        key: Dot-separated key path (e.g., "train.lr").

    Returns:
        The resolved value.

    Raises:
        KeyError: If the key path does not exist in the context.
    """
    parts = key.split(".")
    current = context
    for part in parts:
        if isinstance(current, dict):
            current = current[part]
        else:
            raise KeyError(f"Cannot resolve '{key}': '{part}' is not a dict key")
    return current


def resolve_variables(value: Any, context: dict[str, Any]) -> Any:
    """Recursively resolve variable references in a value.

    Handles strings, lists, and dicts. Strings are interpolated using ${var}
    syntax. Non-string types are returned as-is.

    Args:
        value: The value to resolve (string, list, dict, or scalar).
        context: Variable context for substitution.

    Returns:
        The resolved value with all interpolations applied.
    """
    if isinstance(value, str):
        return interpolate_string(value, context)
    elif isinstance(value, dict):
        return {k: resolve_variables(v, context) for k, v in value.items()}
    elif isinstance(value, list):
        return [resolve_variables(item, context) for item in value]
    return value


def interpolate_string(template: str, context: dict[str, Any]) -> str:
    """Interpolate ${var} references in a template string.

    If the entire string is a single variable reference and the resolved value
    is not a string, the raw value is returned (preserving type). Otherwise,
    all references are substituted as strings.

    Args:
        template: Template string with ${var} placeholders.
        context: Variable context for substitution.

    Returns:
        The interpolated string or raw value.

    Examples:
        >>> interpolate_string("${lr}", {"lr": 0.001})
        0.001
        >>> interpolate_string("train --lr=${lr}", {"lr": 0.001})
        'train --lr=0.001'
    """
    match = INTERPOLATION_PATTERN.fullmatch(template)
    if match:
        # Entire string is a single variable reference - preserve type
        try:
            return _resolve_nested_key(context, match.group(1))
        except KeyError:
            logger.warning("Unresolved variable: ${%s}", match.group(1))
            return template

    def _replace(m: re.Match) -> str:
        key = m.group(1)
        try:
            return str(_resolve_nested_key(context, key))
        except KeyError:
            logger.warning("Unresolved variable: ${%s}", key)
            return m.group(0)

    return INTERPOLATION_PATTERN.sub(_replace, template)
