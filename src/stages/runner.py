"""Stage command execution via subprocess.

Handles spawning shell processes for stage commands, capturing output,
and managing signal handling for graceful interruption.
"""

import logging
import os
import platform
import subprocess
import signal
from pathlib import Path
from typing import Optional

from src.stages.stage import Stage

logger = logging.getLogger(__name__)


class StageCmdFailedError(Exception):
    """Raised when a stage command exits with a non-zero return code."""

    def __init__(self, stage_name: str, cmd: str, return_code: int) -> None:
        self.stage_name = stage_name
        self.cmd = cmd
        self.return_code = return_code
        super().__init__(
            f"Stage '{stage_name}' command failed (exit code {return_code}): {cmd}"
        )


def _get_executable() -> Optional[str]:
    """Determine the shell executable for command execution.

    Returns:
        Path to shell executable, or None on Windows (uses cmd.exe).
    """
    if platform.system() == "Windows":
        return None
    return os.environ.get("SHELL", "/bin/sh")


def _make_cmd(executable: Optional[str], cmd: str) -> list[str]:
    """Construct the subprocess command list.

    Wraps the command with appropriate shell flags to prevent config
    file loading (e.g., --noprofile --norc for bash).

    Args:
        executable: Shell executable path.
        cmd: The command string to execute.

    Returns:
        Command list for subprocess.Popen.
    """
    if executable is None:
        # Windows: use shell=True directly
        return [cmd]

    exe_name = Path(executable).name

    if "bash" in exe_name or "zsh" in exe_name:
        return [executable, "--noprofile", "--norc", "-c", cmd]
    elif "fish" in exe_name:
        return [executable, "--no-config", "-c", cmd]
    else:
        return [executable, "-c", cmd]


def _prepare_env(stage: Stage, run_env: Optional[dict[str, str]] = None) -> dict[str, str]:
    """Prepare the environment variables for stage execution.

    Sets DVC_ROOT and DVC_STAGE variables, and merges any additional
    environment variables.

    Args:
        stage: The stage being executed.
        run_env: Additional environment variables to set.

    Returns:
        Complete environment dictionary for subprocess.
    """
    env = os.environ.copy()
    env["DVC_ROOT"] = str(Path.cwd())
    env["DVC_STAGE"] = stage.name

    if run_env:
        env.update(run_env)

    return env


def cmd_run(
    stage: Stage,
    wdir: Path,
    dry: bool = False,
    run_env: Optional[dict[str, str]] = None,
) -> None:
    """Execute a stage's command via subprocess.

    Args:
        stage: The stage to execute.
        wdir: Working directory for command execution.
        dry: If True, log the command but do not execute.
        run_env: Additional environment variables.

    Raises:
        StageCmdFailedError: If the command exits with non-zero status.
        ValueError: If the stage has no command.
    """
    if not stage.cmd:
        raise ValueError(f"Stage '{stage.name}' has no command to execute")

    cmd_str = stage.cmd
    logger.info("Running stage '%s': %s", stage.name, cmd_str)

    if dry:
        logger.info("[DRY RUN] Would execute: %s (in %s)", cmd_str, wdir)
        return

    executable = _get_executable()
    full_cmd = _make_cmd(executable, cmd_str)
    env = _prepare_env(stage, run_env)
    use_shell = platform.system() == "Windows"

    old_handler = None
    try:
        # Ignore SIGINT in parent during subprocess execution
        if hasattr(signal, "SIGINT"):
            old_handler = signal.signal(signal.SIGINT, signal.SIG_IGN)

        process = subprocess.Popen(
            full_cmd,
            cwd=str(wdir),
            env=env,
            shell=use_shell,
            close_fds=os.name != "nt",
        )
        return_code = process.wait()
    finally:
        if old_handler is not None:
            signal.signal(signal.SIGINT, old_handler)

    if return_code != 0:
        raise StageCmdFailedError(stage.name, cmd_str, return_code)

    logger.info("Stage '%s' completed successfully", stage.name)


def run_stage(
    stage: Stage,
    wdir: Path,
    dry: bool = False,
    force: bool = False,
    run_env: Optional[dict[str, str]] = None,
) -> None:
    """Execute a stage, handling pre/post execution steps.

    This is the main entry point for stage execution. It logs the execution
    context and delegates to cmd_run for actual subprocess invocation.

    Args:
        stage: The stage to execute.
        wdir: Working directory for command execution.
        dry: If True, print the command without executing.
        force: If True, skip run-cache lookup.
        run_env: Additional environment variables.

    Raises:
        StageCmdFailedError: If the command fails.
    """
    if stage.is_data_source:
        logger.info("Stage '%s' is a data source, skipping execution", stage.name)
        return

    if stage.frozen:
        logger.warning("Stage '%s' is frozen, skipping execution", stage.name)
        return

    logger.info("=" * 60)
    logger.info("Executing stage: %s", stage.name)
    logger.info("Working directory: %s", wdir)
    logger.info("Command: %s", stage.cmd)
    logger.info("=" * 60)

    cmd_run(stage, wdir, dry=dry, run_env=run_env)
