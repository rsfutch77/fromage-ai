"""Summarise the final evaluation of each training seed collected from Crucible.

Usage (from the project root):

    python output/random_setup/summarize_seeds.py [SEEDS_DIR [EVAL_FILE]]

Reads SEEDS_DIR/sN/_out/EVAL_FILE (default output/random_setup/seeds and
final_eval.json; final_eval_reseeded.json after reevaluate_seeds.py) for every seed present
and prints each seed's win rate against random and greedy with its Wilson 95%
interval, then the median, spread and the seed holding the median greedy win
rate (the run to promote, so the headline is not a best-of-N pick).
"""

import json
import statistics
import sys
from pathlib import Path

SEEDS_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "output/random_setup/seeds")
EVAL_FILE = sys.argv[2] if len(sys.argv) > 2 else "final_eval.json"

rows = []
for path in sorted(SEEDS_DIR.glob(f"s*/_out/{EVAL_FILE}"), key=lambda p: int(p.parts[-3][1:])):
    record = json.loads(path.read_text(encoding="utf-8"))
    by_opp = {r["opponent"]: r for r in record["results"]}
    rows.append((record["seed"], by_opp))

print(f"{len(rows)} seeds, {rows[0][1]['greedy']['n_games'] if rows else 0} held-out games per opponent")
print(f"{'seed':>4}  {'vs random':>24}  {'vs greedy':>24}  {'PP delta greedy':>15}")
for seed, r in rows:
    rnd, gr = r["random"], r["greedy"]
    print(
        f"{seed:>4}  {rnd['win_rate']:.3f} ({rnd['win_rate_low']:.3f} to {rnd['win_rate_high']:.3f})"
        f"  {gr['win_rate']:.3f} ({gr['win_rate_low']:.3f} to {gr['win_rate_high']:.3f})"
        f"  {gr['mean_pp_delta']:+15.1f}"
    )

if rows:
    greedy = [r["greedy"]["win_rate"] for _, r in rows]
    median = statistics.median(greedy)
    print(f"greedy win rate: median {median:.3f}, min {min(greedy):.3f}, max {max(greedy):.3f}"
          + (f", sd {statistics.stdev(greedy):.3f}" if len(greedy) > 1 else ""))
    seed, _ = min(rows, key=lambda row: (abs(row[1]["greedy"]["win_rate"] - median), row[0]))
    print(f"median run: seed {seed}")
