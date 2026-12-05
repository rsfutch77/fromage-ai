"""Mean in-training win rate against greedy at each checkpoint, pooled over seeds.

Usage (from the project root):

    python output/random_setup/learning_curve_by_length.py SEEDS_DIR [SEEDS_DIR ...]

Each training log row holds a 100-game evaluation against three greedy players.
Pooling the seeds gives about 100 x seeds games per checkpoint, so the curve
shows whether the agent still improves late in training. Wilson 95% intervals
treat the pooled games as independent.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from src.ai.evaluation import wilson_interval

for seeds_dir in map(Path, sys.argv[1:]):
    wins = defaultdict(float)
    games = defaultdict(int)
    for log in seeds_dir.glob("s*/_out/training_log.jsonl"):
        for line in log.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                wins[row["game"]] += row["win_rate_greedy"] * row["eval_games"]
                games[row["game"]] += row["eval_games"]
    print(f"=== {seeds_dir}")
    for game in sorted(games):
        n = games[game]
        low, high = wilson_interval(wins[game], n)
        print(f"{game:>6}  {wins[game] / n:.3f} ({low:.3f} to {high:.3f})  n={n}")
