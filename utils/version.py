"""Code version for reproducibility fingerprints: `git describe --tags --always --dirty`."""
from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def code_version() -> str:
    """e.g. 'phase-10-3-g085b0a7' or '…-dirty' with uncommitted changes; 'unknown' without git.
    Cached: the code cannot change while the process runs (the dev reloader restarts it)."""
    try:
        out = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], cwd=ROOT,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"
