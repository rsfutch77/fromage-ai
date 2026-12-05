"""Rewrite QAgent model files so they load without pickle.

Usage (from the project root)::

    python tools/resave_models.py PATH [PATH ...]

Each PATH is a ``.npz`` model or a directory searched recursively for them.
Models saved before string arrays were used store their config and encoding
as object arrays, which ``numpy.load`` reads only with pickle enabled, and
``QAgent.load`` no longer enables it. This script opens each file WITH
pickle, so run it only on files you made yourself, and writes the same
arrays back with those object arrays as string arrays. Files that already
load without pickle are left untouched.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np


def resave(path: Path) -> bool:
    """Rewrite *path* without object arrays. Returns True if it changed."""
    with np.load(path, allow_pickle=True) as npz:
        arrays = {k: npz[k] for k in npz.files}
    if not any(a.dtype == object for a in arrays.values()):
        return False
    fixed = {k: (a.astype(np.str_) if a.dtype == object else a) for k, a in arrays.items()}
    np.savez(path, **fixed)
    return True


def main(argv: list[str]) -> int:
    paths: list[Path] = []
    for arg in argv:
        p = Path(arg)
        paths.extend(sorted(p.rglob("*.npz")) if p.is_dir() else [p])
    changed = sum(resave(p) for p in paths)
    print(f"{changed} of {len(paths)} model files rewritten without object arrays")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
