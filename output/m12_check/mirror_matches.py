"""Seat advantage for random and greedy play: one policy in all four seats, seats fixed.

Usage (from the project root, output goes to output/m12_check/):

    PYTHONPATH=. python output/m12_check/mirror_matches.py 1000 > output/m12_check/mirror_matches.log
"""

import sys

from src.ai.evaluation import mirror_match
from src.game.data_loader import GameDataLoader

n_games = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
data = GameDataLoader()
for policy in ("random", "greedy"):
    r = mirror_match(policy, n_games, data)
    print(f"{policy} x4, {n_games} games, seats fixed")
    for seat in range(4):
        print(f"  seat {seat}: win {r['seat_win_rate'][seat]:.3f} "
              f"[{r['seat_low'][seat]:.3f}, {r['seat_high'][seat]:.3f}]  "
              f"mean score {r['seat_mean_score'][seat]:.1f}")
    sys.stdout.flush()
