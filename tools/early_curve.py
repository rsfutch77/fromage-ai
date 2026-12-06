"""Measure a training run's win rate over its first games, every few games.

Usage (from the project root)::

    python tools/early_curve.py CONFIG SEED GAMES EVERY EVAL_GAMES OUT [WORKERS]

Replays the first GAMES training games of the run that CONFIG and SEED
describe, saves the agent at game 0 and every EVERY games under
OUT/snapshots/, evaluates each snapshot over EVAL_GAMES held-out games
against random and against greedy opponents on WORKERS processes (default
19), and writes OUT/early_curve.jsonl. Chart L2 reads that file
(``src.analysis.early_curve_plot``). See ``src.ai.learning_curve``.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.ai.learning_curve import evaluate_snapshots, save_snapshots, write_curve  # noqa: E402

logger = logging.getLogger("early_curve")


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
    logger.setLevel(logging.INFO)
    config_path, seed, games, every, eval_games, out = argv[:6]
    workers = int(argv[6]) if len(argv) > 6 else 19
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    out_dir = Path(out)

    logger.info("Replaying %s training games, seed %s, snapshot every %s", games, seed, every)
    paths = save_snapshots(config, int(seed), int(games), int(every), out_dir / "snapshots")
    logger.info("Evaluating %d snapshots over %s games per opponent", len(paths), eval_games)
    entries = evaluate_snapshots(paths, int(eval_games), workers)
    write_curve(entries, out_dir / "early_curve.jsonl")
    logger.info("Wrote %s", out_dir / "early_curve.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
