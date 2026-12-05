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


def test_model_eval_keeps_training_record(tmp_path):
    """Evaluating a saved model in a run's directory leaves final_eval.json alone."""
    out = str(tmp_path / "run")
    train_args = SimpleNamespace(out=out, model=None, config="cfg.json", games=30, seed=4, eval_games=10)
    _write_final_eval(train_args, [{"opponent": "greedy", "win_rate": 0.5}])
    model_args = SimpleNamespace(out=out, model="run/models/trained_agent.npz", config="cfg.json",
                                 games=6000, seed=None, eval_games=10)
    path = _write_final_eval(model_args, [{"opponent": "greedy", "win_rate": 0.6}])
    assert path.name == "model_eval.json"
    record = json.loads((tmp_path / "run" / "final_eval.json").read_text(encoding="utf-8"))
    assert record["seed"] == 4 and record["games"] == 30
