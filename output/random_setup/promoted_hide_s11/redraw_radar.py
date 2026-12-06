"""Redraw chart 7 from the seed 11 self-play games and copy it to output/plots.

Usage (from the project root):
    PYTHONPATH=. python output/random_setup/promoted_hide_s11/redraw_radar.py
"""
import shutil
from pathlib import Path

from src.analysis import plots
from src.analysis.results_db import ResultsDB

HERE = Path(__file__).parent
db = ResultsDB(HERE / "self_play" / "results.db")
plots.plot_winner_vs_loser_radar(db, HERE / "self_play" / "plots")
shutil.copy(HERE / "self_play" / "plots" / "chart_07_winner_vs_loser_radar.png", Path("output/plots"))
