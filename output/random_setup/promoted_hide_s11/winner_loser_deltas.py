"""Print winners' minus losers' mean points per scoring category, and venue means.

Usage (from the project root):
    PYTHONPATH=. python output/random_setup/promoted_hide_s11/winner_loser_deltas.py
Reads the self-play games in promoted_hide_s11/self_play/results.db (one run label).
"""
from pathlib import Path

import numpy as np

from src.analysis.results_db import ResultsDB

CATS = ["festival", "villes", "fromagerie", "bistro", "orders", "fruit", "headquarters", "unused_resources"]
rows = ResultsDB(Path(__file__).parent / "self_play" / "results.db").fetch_scores()
win = [r for r in rows if r["is_winner"]]
lose = [r for r in rows if not r["is_winner"]]
print(f"{len(rows)} player rows, {len(win)} winners")
for c in CATS:
    w, lo = np.mean([r[c] for r in win]), np.mean([r[c] for r in lose])
    print(f"{c:18s} all {np.mean([r[c] for r in rows]):6.2f}  winners {w:6.2f}  losers {lo:6.2f}  delta {w - lo:+.2f}")
