"""Run Node from a test."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def node(*args, timeout=60) -> subprocess.CompletedProcess:
    """Runs in the repository root. Raises FileNotFoundError where Node is not installed."""
    return subprocess.run(
        ["node", *map(str, args)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=timeout
    )
