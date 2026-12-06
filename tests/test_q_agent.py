"""Tests for the afterstate QAgent. See requirements sections 10.1 and 14.1."""

import tempfile
from pathlib import Path

import numpy as np
import pytest

import src.ai.q_agent as q_agent_module
from src.ai.q_agent import LegacyModelError, QAgent
from src.ai.state_encoder import STATE_VECTOR_SIZE
from src.game.actions import TurnAction, all_legal_turn_actions
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader


@pytest.fixture(scope="module")
def data():
    return GameDataLoader()


@pytest.fixture(scope="module")
def state(data):
    return setup_game(data, seed=7)


@pytest.fixture(scope="module")
def config():
    return {
        "epsilon_start": 0.0,
        "epsilon_end": 0.05,
        "epsilon_decay_games": 5000,
        "alpha": 0.1,
        "gamma": 1.0,
        "model_save_dir": "models/",
        "use_network_approx": False,
    }


@pytest.fixture(scope="module")
def agent(data, config):
    return QAgent(data=data, config=config, seed=0)


def _random_weights(agent: QAgent, seed: int) -> None:
    agent._weights = np.random.default_rng(seed).normal(0, 1, agent._weights.shape)
    agent._bias = 0.0


# ---------------------------------------------------------------------------
# choose_action
# ---------------------------------------------------------------------------

def test_choose_action_returns_turn_action(agent, state):
    """choose_action must return a TurnAction instance."""
    assert isinstance(agent.choose_action(state, 0), TurnAction)


def test_choose_action_is_legal(agent, state, data):
    """Returned action must be in the legal action set."""
    legal = all_legal_turn_actions(state, 0, data)
    assert agent.choose_action(state, 0) in legal


def test_epsilon_one_random(data, config, state):
    """With ε=1.0 the agent selects uniformly at random; results vary over runs."""
    agent_random = QAgent(data=data, config=dict(config, epsilon_start=1.0), seed=None)
    choices = [agent_random.choose_action(state, 0) for _ in range(30)]
    assert all(isinstance(c, TurnAction) for c in choices)
    unique = {(str(c.gather), c.use_barn, len(c.make_cheese)) for c in choices}
    assert len(unique) >= 2, "Random agent should produce varied choices over 30 draws"


def test_decide_returns_afterstate_of_action(agent, state, data):
    """decide() returns the real state the chosen action leads to, and the decision records its preview."""
    from src.ai.state_encoder import encode_state
    from src.game.engine import apply_turn

    action, after, decision = QAgent(data=data, config=agent._config, seed=5).decide(state, 0)
    real = apply_turn(state, 0, action, data)
    np.testing.assert_allclose(encode_state(after, 0, data), encode_state(real, 0, data))
    assert after.order_card_deck == real.order_card_deck
    legal, _afters, features, _partials = QAgent(data=data, config=agent._config, seed=5).preview_moves(state, 0)
    assert legal[decision.chosen] == action
    np.testing.assert_allclose(decision.chosen_features, features[decision.chosen])


def test_choice_does_not_depend_on_list_order(data, config, state, monkeypatch):
    """Reversing the legal-move list must not change which afterstate is chosen.

    The index-based encoding this replaced chose by list position, so its
    choice moved with the list. Requirement 14.1.6.
    """
    agent = QAgent(data=data, config=config, seed=0)
    _random_weights(agent, seed=11)
    _a1, _s1, first = agent.decide(state, 0)
    agent = QAgent(data=data, config=config, seed=0)
    _random_weights(agent, seed=11)

    original = q_agent_module.all_legal_turn_actions
    monkeypatch.setattr(
        q_agent_module, "all_legal_turn_actions",
        lambda s, p, d: list(reversed(original(s, p, d))),
    )
    _a2, _s2, second = agent.decide(state, 0)

    np.testing.assert_allclose(first.chosen_features, second.chosen_features)
    assert first.chosen_partial == second.chosen_partial


def test_untrained_agent_breaks_ties_at_random(data, config, state):
    """With V = 0 the agent picks among the highest-partial moves at random, like GreedyAgent (14.1.7)."""
    agent = QAgent(data=data, config=config, seed=0)
    _legal, _afters, _features, partials = agent.preview_moves(state, 0)
    best = set(np.flatnonzero(partials == partials.max()).tolist())
    picks = {QAgent(data=data, config=config, seed=s).decide(state, 0)[2].chosen for s in range(40)}
    assert picks <= best
    if len(best) > 1:
        assert len(picks) > 1


def test_move_values_differ_between_afterstates(data, config, state):
    """Moves leading to different afterstates get different values."""
    agent = QAgent(data=data, config=config, seed=0)
    _random_weights(agent, seed=5)
    _legal, _afters, features, partials = agent.preview_moves(state, 0)
    scores = agent.move_scores(features, partials)
    assert features.shape == (len(partials), STATE_VECTOR_SIZE)
    assert len(np.unique(np.round(scores, 9))) > 1


# ---------------------------------------------------------------------------
# update_value
# ---------------------------------------------------------------------------

def test_update_moves_value_towards_target(data, config, state):
    """A TD step must move V(x) towards the target and change weights and bias."""
    agent = QAgent(data=data, config=dict(config, alpha=0.01), seed=1)
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    x = features[0]
    before = agent.value(x)
    agent.update_value(x, target=5.0)
    after = agent.value(x)
    assert abs(5.0 - after) < abs(5.0 - before)
    assert agent._bias != 0.0
    assert np.any(agent._weights != 0.0)


def test_update_network_changes_params(data, state):
    """Network params must change after an update when use_network_approx=True."""
    net_config = {"epsilon_start": 0.0, "alpha": 0.01, "gamma": 1.0, "use_network_approx": True}
    agent = QAgent(data=data, config=net_config, seed=2)
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    W1_before = agent._params["W1"].copy()
    agent.update_value(features[0], target=5.0)
    assert not np.array_equal(agent._params["W1"], W1_before)


def test_update_clips_error(data, config, state):
    """The returned TD error is clipped to td_clip."""
    agent = QAgent(data=data, config=dict(config, td_clip=2.0), seed=1)
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    assert agent.update_value(features[0], target=100.0) == pytest.approx(2.0)


def test_max_step_norm_bounds_whole_network_step(data, state):
    """With max_step_norm set, no parameter step exceeds it in total L2 norm (14.6.1)."""
    net_config = {"alpha": 1.0, "td_clip": 1e9, "weight_decay": 0.0,
                  "use_network_approx": True, "max_step_norm": 0.5}
    agent = QAgent(data=data, config=net_config, seed=2)
    for key in ("W1", "W2", "W3"):
        agent._params[key] = agent._params[key] * 100.0
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    before = {k: v.copy() for k, v in agent._params.items()}
    agent.update_value(features[0], target=1000.0)
    step = np.sqrt(sum(np.sum((agent._params[k] - before[k]) ** 2) for k in before))
    assert step == pytest.approx(0.5, rel=1e-4)


# ---------------------------------------------------------------------------
# save / load
# ---------------------------------------------------------------------------

def test_save_load_roundtrip_linear(data, config, state):
    """save then load must preserve weights, bias and epsilon exactly."""
    agent = QAgent(data=data, config=dict(config, epsilon_start=0.3), seed=3)
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    agent.update_value(features[0], target=3.0)

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "test_agent.npz"
        agent.save(path)
        loaded = QAgent.load(path, data)

    np.testing.assert_array_equal(loaded._weights, agent._weights)
    assert loaded._bias == agent._bias
    assert loaded._epsilon == agent._epsilon


def test_save_load_roundtrip_network(data, state):
    """save then load must preserve network params."""
    net_config = {"epsilon_start": 0.5, "alpha": 0.01, "gamma": 1.0, "use_network_approx": True}
    agent = QAgent(data=data, config=net_config, seed=4)
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    agent.update_value(features[0], target=3.0)

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "net_agent.npz"
        agent.save(path)
        loaded = QAgent.load(path, data)

    for key in ("W1", "b1", "W2", "b2", "W3", "b3"):
        np.testing.assert_array_equal(loaded._params[key], agent._params[key])


def test_load_legacy_model_raises(data, config):
    """A model saved before the afterstate encoding must not load silently."""
    import json

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "legacy.npz"
        np.savez(
            path,
            weights=np.zeros(492),
            config=np.array([json.dumps(config)], dtype=object),
            epsilon=np.array([0.05]),
        )
        with pytest.raises(LegacyModelError):
            QAgent.load(path, data)


# ---------------------------------------------------------------------------
# reward_mode (requirement 14.4.1)
# ---------------------------------------------------------------------------

def test_margin_helper():
    from src.ai.q_agent import margin

    assert margin([10, 4, 6, 8], 0, "mean") == pytest.approx(4.0)
    assert margin([10, 4, 6, 8], 0, "best") == pytest.approx(2.0)
    assert margin([3, 4, 6, 8], 0, "best") == pytest.approx(-5.0)


@pytest.mark.parametrize("reference", ["mean", "best"])
def test_margin_partial_matches_scores(data, config, reference):
    """Under margin mode, partial() is own partial score minus the reference opponent."""
    from src.ai.q_agent import margin
    from src.game.scoring import partial_score

    played = setup_game(data, seed=3)
    rnd = QAgent(data=data, config=dict(config, epsilon_start=1.0), seed=1)
    for pid in range(4):
        _a, played, _d = rnd.decide(played, pid)
    agent = QAgent(data=data, config=dict(config, reward_mode="margin", margin_reference=reference))
    points = [partial_score(played, p, data) for p in range(4)]
    for pid in range(4):
        assert agent.partial(played, pid) == pytest.approx(margin(points, pid, reference))


def test_final_value_by_mode(data, config):
    from src.game.scoring import ScoreBreakdown

    def sb(pid, total, tokens):
        return ScoreBreakdown(pid, 0, 0, 0, 0, 0, 0, 0, 0, total, tokens)

    scores = [sb(0, 50, 8), sb(1, 40, 0), sb(2, 60, 16), sb(3, 30, 0)]
    plain = QAgent(data=data, config=config)
    mean = QAgent(data=data, config=dict(config, reward_mode="margin"))
    best = QAgent(data=data, config=dict(config, reward_mode="margin", margin_reference="best"))
    assert plain.final_value(scores, 0) == pytest.approx(50.5)
    assert mean.final_value(scores, 0) == pytest.approx(50.5 - (40 + 61 + 30) / 3)
    assert best.final_value(scores, 0) == pytest.approx(50.5 - 61)


@pytest.mark.parametrize("key, value", [("reward_mode", "rank"), ("margin_reference", "median")])
def test_unknown_reward_settings_raise(data, config, key, value):
    with pytest.raises(ValueError):
        QAgent(data=data, config=dict(config, **{key: value}))


def test_max_step_norm_includes_weight_decay(data, state):
    """With zero error, weight decay alone must still respect the step cap."""
    capped = {"alpha": 0.1, "weight_decay": 1e-4, "max_step_norm": 0.001, "use_network_approx": False}
    agent = QAgent(data=data, config=capped, seed=0)
    agent._weights = np.full(agent._weights.shape, 20.0 / np.sqrt(agent._weights.size))
    _legal, _afters, features, _partials = agent.preview_moves(state, 0)
    before = agent._weights.copy()
    agent.update_value(features[0], target=agent.value(features[0]))
    assert np.linalg.norm(agent._weights - before) == pytest.approx(0.001, rel=1e-6)


def test_saved_model_loads_without_pickle(data, config):
    agent = QAgent(data=data, config=config, seed=0)
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "agent.npz"
        agent.save(path)
        with np.load(path, allow_pickle=False) as npz:
            for key in npz.files:
                npz[key]
        QAgent.load(path, data)


def test_object_array_model_needs_resave(data, config):
    """A model with object arrays is refused, and tools/resave_models.py fixes it."""
    import json
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    from resave_models import resave

    agent = QAgent(data=data, config=config, seed=0)
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "old.npz"
        np.savez(
            path,
            config=np.array([json.dumps(config)], dtype=object),
            epsilon=np.array([0.05]),
            action_encoding=np.array([q_agent_module.ACTION_ENCODING], dtype=object),
            weights=agent._weights,
            bias=np.array([0.0]),
        )
        with pytest.raises(ValueError, match="resave_models"):
            QAgent.load(path, data)
        assert resave(path) is True
        assert resave(path) is False
        loaded = QAgent.load(path, data)
    np.testing.assert_array_equal(loaded._weights, agent._weights)
