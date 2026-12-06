"""Evaluate one seed's early snapshots and write its early_curve.jsonl.

Usage (from the project root):

    PYTHONPATH=. python output/random_setup/evaluate_early_curve.py SEED_DIR [EVAL_GAMES] [WORKERS]

SEED_DIR holds snapshots/ from early_snapshots_all.py; writes
SEED_DIR/early_curve.jsonl. Defaults: 200 games per opponent, 19 workers.
"""
import sys
from pathlib import Path

from src.ai.learning_curve import evaluate_snapshots, write_curve

if __name__ == "__main__":
    seed_dir = Path(sys.argv[1])
    eval_games = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 19
    paths = sorted((seed_dir / "snapshots").glob("snapshot_*.npz"), key=lambda p: int(p.stem.split("_")[1]))
    write_curve(evaluate_snapshots(paths, eval_games, workers), seed_dir / "early_curve.jsonl")
    print(f"wrote {seed_dir / 'early_curve.jsonl'}")
