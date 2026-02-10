"""Pipeline definition parsing and variable interpolation.

This module handles reading dvc.yaml files, expanding foreach/matrix constructs,
and resolving variable interpolations from params files.
"""

from src.parsing.resolver import DataResolver, load_pipeline_file
from src.parsing.interpolate import interpolate_string, resolve_variables

__all__ = ["DataResolver", "load_pipeline_file", "interpolate_string", "resolve_variables"]
