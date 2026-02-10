"""Lockfile management for recording and comparing pipeline state.

Handles reading dvc.lock files, serializing stage execution results
to the lockfile format, and writing updated lockfiles after reproduction.
"""

from src.lockfile.reader import load_lockfile
from src.lockfile.writer import write_lockfile, update_lockfile
from src.lockfile.serialize import to_lockfile_entry, to_lockfile

__all__ = [
    "load_lockfile",
    "write_lockfile",
    "update_lockfile",
    "to_lockfile_entry",
    "to_lockfile",
]
