"""Tests for helpers in src/train.py. Requirement 14.7.3."""

from __future__ import annotations

import json
from types import SimpleNamespace

from src.ai.evaluation import seat_win_rates
from src.train import _seat_line, _write_final_eval


def test_seat_rates_split_shared_wins():
    results = [SimpleNamespace(winner_ids=[0]), SimpleNamespace(winner_ids=[0, 3])]
    assert seat_win_rates(results) == [0.75, 0.0, 0.0, 0.25]


def test_seat_line_formats_each_seat_with_interval():
    line = _seat_line("Greedy x4", [0.25, 0.25, 0.25, 0.25], 100)
    assert line.startswith("Seat advantage, Greedy x4: seat 0 0.250 (0.")
    assert line.count("seat ") == 4


def test_final_eval_written_as_json(tmp_path):
    args = SimpleNamespace(
        out=str(tmp_path / "run"), model=None, config="cfg.json", games=30, seed=4, eval_games=10,
    )
    results = [{"opponent": "greedy", "win_rate": 0.5}]
    path = _write_final_eval(args, results)
    record = json.loads(path.read_text(encoding="utf-8"))
    assert path.name == "final_eval.json"
    assert record["seed"] == 4 and record["games"] == 30 and record["results"] == results
