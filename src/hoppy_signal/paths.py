"""Locate the git checkout that holds sample data and the output directory."""

from __future__ import annotations

import os
from pathlib import Path


def _is_root(path: Path) -> bool:
    return (path / "pyproject.toml").is_file() and (path / "src" / "hoppy_signal").is_dir()


def repo_root() -> Path:
    """Return the hoppy-eth-daily-signal checkout.

    `HOPPY_SIGNAL_ROOT` wins. Otherwise walk upward from the working directory,
    then fall back to the source tree that contains this file.
    """
    env = os.environ.get("HOPPY_SIGNAL_ROOT", "").strip()
    if env:
        root = Path(env).expanduser().resolve()
        if not _is_root(root):
            raise FileNotFoundError(f"HOPPY_SIGNAL_ROOT={root} is not the signal checkout")
        return root
    cwd = Path.cwd().resolve()
    for candidate in [cwd, *cwd.parents]:
        if _is_root(candidate):
            return candidate
    here = Path(__file__).resolve()
    if len(here.parents) >= 3 and _is_root(here.parents[2]):
        return here.parents[2]
    raise FileNotFoundError(
        "Cannot find the hoppy-eth-daily-signal checkout. "
        "Run from the repository root or set HOPPY_SIGNAL_ROOT."
    )
