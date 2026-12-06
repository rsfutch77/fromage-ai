"""Evaluate agents with deck-order-free previews (14.1.9), on 500 held-out games each.

Usage (from the project root):
    PYTHONPATH=. python output/random_setup/hidden_deck_check/evaluate_fair.py

Rows: the seed 5 model trained before 14.1.9 (output/random_setup/seeds_fix/s5)
against random and greedy, and GreedyAgent against random. Each evaluation is
split into blocks of 50 games on 19 processes; the pooled win rate carries a
Wilson interval. Writes results.json next to this script.
"""
import json
import multiprocessing
import os
from pathlib import Path

N, BLOCK = 500, 50
MODEL = "output/random_setup/seeds_fix/s5/_out/models/trained_agent.npz"
ROWS = [("seed 5 model (trained before 14.1.9)", "model", "random"),
        ("seed 5 model (trained before 14.1.9)", "model", "greedy"),
        ("GreedyAgent", "greedy", "random")]


def run(task):
    from src.ai.evaluation import evaluate
    from src.ai.greedy_agent import GreedyAgent
    from src.ai.q_agent import QAgent
    from src.game.data_loader import GameDataLoader

    row, kind, opponent, first = task
    data = GameDataLoader()
    agent = QAgent.load(Path(MODEL), data) if kind == "model" else GreedyAgent(data, seed=0)
    result = evaluate(agent, BLOCK, data, opponent=opponent, first_game=first)
    return row, result["win_rate"] * BLOCK


if __name__ == "__main__":
    from src.ai.evaluation import wilson_interval

    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[var] = "1"
    tasks = [(i, kind, opp, first) for i, (_n, kind, opp) in enumerate(ROWS) for first in range(0, N, BLOCK)]
    wins = [0.0] * len(ROWS)
    with multiprocessing.get_context("spawn").Pool(19) as pool:
        for row, w in pool.imap_unordered(run, tasks):
            wins[row] += w
    out = []
    for (name, _kind, opp), w in zip(ROWS, wins):
        low, high = wilson_interval(w, N)
        out.append({"agent": name, "opponent": opp, "n_games": N, "win_rate": w / N, "low": low, "high": high})
        print(f"{name:40s} vs 3 {opp:6s} {w / N:.3f} ({low:.3f} to {high:.3f})")
    (Path(__file__).parent / "results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
