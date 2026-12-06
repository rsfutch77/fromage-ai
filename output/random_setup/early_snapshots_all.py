"""Replay the first 1000 training games of all 16 seeds and save snapshots every 50 games.

Usage (from the project root):

    PYTHONPATH=. python output/random_setup/early_snapshots_all.py

Writes output/random_setup/early_curve_fix/sN/snapshots/snapshot_G.npz for
seeds 0 to 15, one seed per process (16 processes). Evaluate the chosen
seed's snapshots with src.ai.learning_curve.evaluate_snapshots.
"""

import json
import multiprocessing
import os
from pathlib import Path

CONFIG = Path("output/m12_check/config_mc_a0.0003.json")
OUT = Path("output/random_setup/early_curve_fix")


def replay(seed: int) -> int:
    from src.ai.learning_curve import save_snapshots

    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    save_snapshots(config, seed, 1000, 50, OUT / f"s{seed}" / "snapshots")
    return seed


if __name__ == "__main__":
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"
    with multiprocessing.get_context("spawn").Pool(16) as pool:
        for seed in pool.imap_unordered(replay, range(16)):
            print(f"seed {seed} done", flush=True)
