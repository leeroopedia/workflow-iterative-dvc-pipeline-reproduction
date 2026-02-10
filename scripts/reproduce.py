#!/usr/bin/env python3
"""Reproduce a DVC pipeline by executing stages in dependency order.

Reads dvc.yaml to determine the pipeline structure, checks which stages
are stale by comparing file hashes against dvc.lock, and executes only
the stages whose dependencies have changed.

Usage:
    python scripts/reproduce.py
    python scripts/reproduce.py train evaluate
    python scripts/reproduce.py --force --downstream train
    python scripts/reproduce.py --dry
    python scripts/reproduce.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.reproduce import reproduce

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Target selection
    parser.add_argument(
        "targets",
        nargs="*",
        default=None,
        help="Stage names to reproduce (default: all stages)",
    )

    # Execution control
    parser.add_argument(
        "-f", "--force",
        action="store_true",
        help="Force re-execution of all targeted stages",
    )
    parser.add_argument(
        "--dry",
        action="store_true",
        help="Print execution plan without running commands",
    )
    parser.add_argument(
        "-s", "--single-item",
        action="store_true",
        help="Run only the named stage without graph traversal",
    )

    # Scope control
    parser.add_argument(
        "-p", "--pipeline",
        action="store_true",
        help="Reproduce entire pipeline(s) containing targets",
    )
    parser.add_argument(
        "--downstream",
        action="store_true",
        help="Include stages downstream of targets",
    )
    parser.add_argument(
        "--force-downstream",
        action="store_true",
        help="Force re-execution of all stages downstream of any changed stage",
    )

    # Data handling
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="Do not treat missing outputs as changes",
    )

    # Error handling
    error_group = parser.add_mutually_exclusive_group()
    error_group.add_argument(
        "-k", "--keep-going",
        action="store_const",
        const="keep-going",
        dest="on_error",
        help="Continue independent branches after a failure",
    )
    error_group.add_argument(
        "--ignore-errors",
        action="store_const",
        const="ignore",
        dest="on_error",
        help="Continue all execution regardless of failures",
    )

    # File paths
    parser.add_argument(
        "--file",
        default="dvc.yaml",
        help="Path to pipeline file (default: dvc.yaml)",
    )
    parser.add_argument(
        "--lockfile",
        default="dvc.lock",
        help="Path to lockfile (default: dvc.lock)",
    )
    parser.add_argument(
        "-C", "--directory",
        default=".",
        help="Working directory (default: current directory)",
    )

    # Verbosity
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress info messages",
    )

    parser.set_defaults(on_error="fail")
    args = parser.parse_args()

    # Configure logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif args.quiet:
        logging.getLogger().setLevel(logging.WARNING)

    targets = args.targets if args.targets else None

    try:
        executed = reproduce(
            pipeline_file=args.file,
            lockfile=args.lockfile,
            wdir=args.directory,
            targets=targets,
            force=args.force,
            dry=args.dry,
            single_item=args.single_item,
            pipeline=args.pipeline,
            downstream=args.downstream,
            force_downstream=args.force_downstream,
            allow_missing=args.allow_missing,
            on_error=args.on_error,
        )

        if not executed:
            print("Pipeline is up to date.")
        else:
            print(f"Reproduced {len(executed)} stage(s): {', '.join(executed)}")

        return 0

    except FileNotFoundError as exc:
        logger.error("File not found: %s", exc)
        return 1
    except Exception as exc:
        logger.error("Reproduction failed: %s", exc)
        if args.verbose:
            logger.exception("Full traceback:")
        return 1


if __name__ == "__main__":
    sys.exit(main())
