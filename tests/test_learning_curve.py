"""Tests for the early learning curve: src/ai/learning_curve.py and chart L2."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from src.ai.learning_curve import evaluate_snapshots, save_snapshots, write_curve
from src.ai.q_agent import QAgent
from src.ai.training import train
from src.analysis.early_curve_plot import final_note, first_game_above_equal, plot_early_win_rate, read_curve
from src.game.data_loader import GameDataLoader


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def _config(tmp_path: Path) -> dict:
    return {
        "epsilon_start": 0.5, "epsilon_end": 0.05, "epsilon_decay_games": 4,
        "alpha": 0.01, "gamma": 1.0, "use_network_approx": False,
        "model_save_dir": str(tmp_path / "models"),
        "training_log": str(tmp_path / "training_log.jsonl"),
        "eval_interval": 2, "eval_games": 2, "checkpoint_interval": 2,
    }


def test_snapshots_match_the_runs_checkpoints(data: GameDataLoader, tmp_path: Path) -> None:
    """A replay gives the run's own agents, though the run also evaluated along the way."""
    config = _config(tmp_path)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))
    train(n_games=4, data=data, config_path=config_path, seed=7)

    paths = save_snapshots(config, 7, 4, 2, tmp_path / "snapshots", data=data)

    assert [p.name for p in paths] == ["snapshot_0.npz", "snapshot_2.npz", "snapshot_4.npz"]
    for game in (2, 4):
        replayed = QAgent.load(tmp_path / "snapshots" / f"snapshot_{game}.npz", data)
        trained = QAgent.load(tmp_path / "models" / f"checkpoint_{game}.npz", data)
        assert np.array_equal(replayed._weights, trained._weights)
        assert replayed._bias == trained._bias
    untrained = QAgent.load(paths[0], data)
    assert not np.any(untrained._weights)


def test_evaluate_snapshots_gives_both_opponents_in_game_order(data: GameDataLoader, tmp_path: Path) -> None:
    paths = save_snapshots(_config(tmp_path), 1, 2, 1, tmp_path / "snapshots", data=data)

    entries = evaluate_snapshots(list(reversed(paths)), eval_games=2, workers=2)

    assert [e["game"] for e in entries] == [0, 1, 2]
    for e in entries:
        assert e["eval_games"] == 2
        for suffix in ("", "_greedy"):
            assert e[f"win_rate_low{suffix}"] <= e[f"win_rate{suffix}"] <= e[f"win_rate_high{suffix}"]


def _entry(game: int, greedy: float, low: float) -> dict:
    return {"game": game, "eval_games": 100, "win_rate": 0.9, "win_rate_low": 0.85, "win_rate_high": 0.95,
            "win_rate_greedy": greedy, "win_rate_low_greedy": low, "win_rate_high_greedy": greedy + 0.08}


def test_first_game_above_equal_needs_the_whole_interval_above() -> None:
    entries = [_entry(0, 0.25, 0.17), _entry(50, 0.32, 0.24), _entry(100, 0.40, 0.31)]
    assert first_game_above_equal(entries) == 100
    assert first_game_above_equal(entries[:2]) is None


def test_chart_L2_from_early_curve(tmp_path: Path) -> None:
    curve = tmp_path / "early_curve.jsonl"
    write_curve([_entry(50, 0.32, 0.24), _entry(0, 0.25, 0.17), _entry(100, 0.40, 0.31)], curve)
    final_eval = tmp_path / "final_eval.json"
    final_eval.write_text(json.dumps({"games": 6000, "results": [
        {"opponent": o, "n_games": 500, "win_rate": w, "win_rate_low": w - 0.03, "win_rate_high": w + 0.03}
        for o, w in (("random", 0.99), ("greedy", 0.8))]}))

    assert [e["game"] for e in read_curve(curve)] == [0, 50, 100]
    out = tmp_path / "plots" / "chart_L2.png"
    plot_early_win_rate(curve, out, final_eval=final_eval)
    assert out.stat().st_size > 0
    assert final_note(final_eval).startswith("After 6000 games: 0.800 vs greedy (0.770 to 0.830)")
