"""Tests for src/ai/training.py. Requirements 11.2.2 and 14.1.3."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src.ai.q_agent import QAgent
from src.ai.training import evaluate, train
from src.game.data_loader import GameDataLoader


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


@pytest.fixture(scope="module")
def mini_config(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Minimal agent config for fast tests (high eval/checkpoint thresholds)."""
    import json
    cfg = {
        "epsilon_start": 0.5,
        "epsilon_end": 0.05,
        "epsilon_decay_games": 10,
        "alpha": 0.01,
        "gamma": 1.0,
        "model_save_dir": str(tmp_path_factory.mktemp("models")),
        "training_log": str(tmp_path_factory.mktemp("output") / "training_log.jsonl"),
        "use_network_approx": False,
        "eval_interval": 100,
        "checkpoint_interval": 100,
    }
    p = tmp_path_factory.mktemp("config") / "agent_config.json"
    p.write_text(json.dumps(cfg))
    return p


def test_train_changes_weights(data: GameDataLoader, mini_config: Path) -> None:
    """Q-weights must differ from their zero-initialised values after training."""
    import json
    config = json.loads(mini_config.read_text())
    initial_agent = QAgent(data=data, config=config)
    initial_weights = initial_agent._weights.copy()

    trained_agent = train(n_games=20, data=data, config_path=mini_config)

    assert not np.array_equal(trained_agent._weights, initial_weights), (
        "Weights unchanged after 20 training games"
    )


def test_train_returns_qagent(data: GameDataLoader, mini_config: Path) -> None:
    """train() must return a QAgent instance."""
    result = train(n_games=5, data=data, config_path=mini_config)
    assert isinstance(result, QAgent)


def test_train_seed_reproduces_run(data: GameDataLoader, mini_config: Path) -> None:
    """The same seed and config give the same weights; another seed does not."""
    a = train(n_games=6, data=data, config_path=mini_config, seed=7)
    b = train(n_games=6, data=data, config_path=mini_config, seed=7)
    c = train(n_games=6, data=data, config_path=mini_config, seed=8)
    assert np.array_equal(a._weights, b._weights)
    assert not np.array_equal(a._weights, c._weights)


def test_evaluate_keys(data: GameDataLoader, mini_config: Path) -> None:
    """evaluate() is re-exported from training and keeps the original keys."""
    import json
    config = json.loads(mini_config.read_text())
    agent = QAgent(data=data, config=config)
    result = evaluate(agent, n_games=4, data=data)

    assert {"win_rate", "mean_pp", "mean_pp_delta_vs_random"} <= set(result.keys())


def test_terminal_target_is_points_remaining(data: GameDataLoader, mini_config: Path) -> None:
    """After many steps on one game's last decision, V approaches final - partial."""
    import json

    from src.ai.training import _run_training_game

    config = dict(json.loads(mini_config.read_text()), epsilon_start=1.0, alpha=0.05, td_clip=1e9)
    agent = QAgent(data=data, config=config, seed=0)
    history, scores = _run_training_game(agent, data, seed=1)
    last = history[0][-1]
    final = next(s for s in scores if s.player_id == 0)
    target = final.total + final.tokens_placed / 16.0 - last.chosen_partial
    # Normalised step so the linear fit converges on a single sample
    norm = float(last.chosen_features @ last.chosen_features) + 1.0
    agent._alpha = 0.5 / norm
    for _ in range(200):
        agent.update_value(last.chosen_features, target)
    assert agent.value(last.chosen_features) == pytest.approx(target, abs=1e-3)


def _recorded_targets(agent: QAgent, history, scores, mode: str) -> list[float]:
    """Run _apply_updates with update_value replaced by a recorder; return the targets."""
    from src.ai.training import _apply_updates

    targets: list[float] = []
    agent.update_value = lambda x, target: targets.append(target) or 0.0  # type: ignore[method-assign]
    _apply_updates(agent, history, scores, mode)
    return targets


def test_monte_carlo_targets_are_final_minus_partial(data: GameDataLoader, mini_config: Path) -> None:
    """Every Monte Carlo target is the player's final result minus the afterstate's partial (14.1.8)."""
    import json

    from src.ai.training import _run_training_game

    agent = QAgent(data=data, config=dict(json.loads(mini_config.read_text()), epsilon_start=1.0), seed=0)
    history, scores = _run_training_game(agent, data, seed=3)
    targets = _recorded_targets(agent, history, scores, "monte_carlo")
    finals = {s.player_id: s.total + s.tokens_placed / 16.0 for s in scores}
    expected = [finals[pid] - d.chosen_partial
                for pid, ds in history.items() for d in reversed(ds)]
    assert targets == pytest.approx(expected)


def test_td0_targets_bootstrap(data: GameDataLoader, mini_config: Path) -> None:
    """Under td0 only each player's last decision uses the final result."""
    import json

    from src.ai.training import _run_training_game

    agent = QAgent(data=data, config=dict(json.loads(mini_config.read_text()), epsilon_start=1.0), seed=0)
    agent._weights = np.full_like(agent._weights, 0.5)
    history, scores = _run_training_game(agent, data, seed=3)
    mc = _recorded_targets(agent, history, scores, "monte_carlo")
    td = _recorded_targets(agent, history, scores, "td0")
    assert td[0] == pytest.approx(mc[0])
    assert td[1] != pytest.approx(mc[1])


def test_unknown_value_target_raises() -> None:
    from src.ai.training import _value_target

    with pytest.raises(ValueError):
        _value_target({"value_target": "sarsa"})


def test_training_log_has_both_opponents(data: GameDataLoader, tmp_path: Path) -> None:
    """Each log line carries random and greedy results with Wilson bounds."""
    import json
    cfg = {
        "epsilon_start": 1.0,
        "epsilon_decay_games": 2,
        "model_save_dir": str(tmp_path / "models"),
        "training_log": str(tmp_path / "log.jsonl"),
        "eval_interval": 2,
        "eval_games": 2,
        "checkpoint_interval": 100,
    }
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg))
    train(n_games=2, data=data, config_path=cfg_path)
    entry = json.loads((tmp_path / "log.jsonl").read_text().splitlines()[0])
    for key in ("win_rate", "win_rate_low", "win_rate_high", "win_rate_greedy",
                "win_rate_low_greedy", "win_rate_high_greedy", "td_error", "value_abs"):
        assert key in entry


def test_evaluate_value_ranges(data: GameDataLoader, mini_config: Path) -> None:
    """evaluate() return values must be in plausible ranges."""
    import json
    config = json.loads(mini_config.read_text())
    agent = QAgent(data=data, config=config)
    result = evaluate(agent, n_games=10, data=data)

    assert 0.0 <= result["win_rate"] <= 1.0, f"win_rate out of range: {result['win_rate']}"
    assert result["mean_pp"] >= 0, f"mean_pp negative: {result['mean_pp']}"
    assert isinstance(result["mean_pp_delta_vs_random"], float)


def test_evaluate_restores_epsilon(data: GameDataLoader, mini_config: Path) -> None:
    """evaluate() must restore agent epsilon to its pre-call value."""
    import json
    config = json.loads(mini_config.read_text())
    agent = QAgent(data=data, config=config)
    agent._epsilon = 0.42
    evaluate(agent, n_games=5, data=data)
    assert agent._epsilon == pytest.approx(0.42)


def test_checkpoint_written(data: GameDataLoader, tmp_path: Path) -> None:
    """A checkpoint file must be created when checkpoint_interval is reached."""
    import json
    cfg = {
        "epsilon_start": 1.0,
        "epsilon_end": 0.05,
        "epsilon_decay_games": 5,
        "alpha": 0.01,
        "gamma": 1.0,
        "model_save_dir": str(tmp_path / "models"),
        "training_log": str(tmp_path / "training_log.jsonl"),
        "use_network_approx": False,
        "eval_interval": 100,
        "checkpoint_interval": 5,
    }
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg))

    train(n_games=5, data=data, config_path=cfg_path)

    models_dir = tmp_path / "models"
    checkpoints = list(models_dir.glob("checkpoint_*.npz"))
    assert len(checkpoints) >= 1, "No checkpoint file written"
    assert (models_dir / "trained_agent.npz").exists(), "Final model not saved"


def test_rejected_config_keeps_previous_log(data: GameDataLoader, tmp_path: Path) -> None:
    """A config train() rejects must not clear the log of the previous run."""
    import json

    log = tmp_path / "training_log.jsonl"
    log.write_text('{"game": 500}\n', encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "value_target": "monte-carlo",
        "training_log": str(log),
        "model_save_dir": str(tmp_path / "models"),
    }), encoding="utf-8")
    with pytest.raises(ValueError):
        train(n_games=1, data=data, config_path=bad)
    assert log.read_text(encoding="utf-8") == '{"game": 500}\n'
