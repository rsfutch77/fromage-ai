"""Tests for src/ai/evaluation.py. See requirement 14.3."""

from types import SimpleNamespace

import pytest

import src.ai.evaluation as evaluation
from src.ai.evaluation import EVAL_SEED_BASE, evaluate, eval_seed, seat_for, wilson_interval
from src.ai.random_agent import RandomAgent
from src.game.data_loader import GameDataLoader


@pytest.fixture(scope="module")
def data():
    return GameDataLoader()


def test_wilson_known_value():
    """30 of 100 gives roughly 0.219 to 0.396, which contains the 0.25 equal share."""
    low, high = wilson_interval(30, 100)
    assert low == pytest.approx(0.2189, abs=1e-3)
    assert high == pytest.approx(0.3958, abs=1e-3)


def test_wilson_bounds_at_extremes():
    low0, high0 = wilson_interval(0, 10)
    low1, high1 = wilson_interval(10, 10)
    assert low0 == pytest.approx(0.0) and 0.0 < high0 < 1.0
    assert high1 == pytest.approx(1.0) and 0.0 < low1 < 1.0


def test_seats_rotate():
    assert [seat_for(i) for i in range(8)] == [0, 1, 2, 3, 0, 1, 2, 3]


def test_eval_seeds_do_not_overlap_training():
    """Training uses seeds 1..N; evaluation starts far above any training run."""
    assert eval_seed(0) == EVAL_SEED_BASE
    assert EVAL_SEED_BASE > 100_000


def test_evaluate_keys_and_ranges(data):
    agent = RandomAgent(data, seed=0)
    result = evaluate(agent, n_games=4, data=data)
    assert {"win_rate", "win_rate_low", "win_rate_high", "mean_pp", "mean_pp_delta",
            "mean_pp_delta_vs_random", "wins_by_seat", "opponent", "n_games"} <= set(result)
    assert 0.0 <= result["win_rate_low"] <= result["win_rate"] <= result["win_rate_high"] <= 1.0


def test_evaluate_against_greedy_runs(data):
    result = evaluate(RandomAgent(data, seed=0), n_games=2, data=data, opponent="greedy")
    assert result["opponent"] == "greedy"


def test_unknown_opponent_raises(data):
    with pytest.raises(ValueError):
        evaluate(RandomAgent(data, seed=0), n_games=1, data=data, opponent="nobody")


def test_shared_win_is_split(data, monkeypatch):
    """When seats 0 and 1 share every win, the agent scores 0.5 in seats 0 and 1 and 0 elsewhere."""
    def fake_run_game(agents, data, seed=None):
        scores = [SimpleNamespace(player_id=p, total=10) for p in range(4)]
        return SimpleNamespace(scores=scores, winner_ids=[0, 1])

    monkeypatch.setattr(evaluation, "run_game", fake_run_game)
    result = evaluate(RandomAgent(data, seed=0), n_games=4, data=data)
    assert result["wins_by_seat"] == [0.5, 0.5, 0.0, 0.0]
    assert result["win_rate"] == pytest.approx(0.25)


def test_evaluate_restores_epsilon(data, monkeypatch):
    agent = RandomAgent(data, seed=0)
    agent._epsilon = 0.42
    evaluate(agent, n_games=1, data=data)
    assert agent._epsilon == pytest.approx(0.42)


# ---------------------------------------------------------------------------
# mirror_match (requirement 14.7.3)
# ---------------------------------------------------------------------------

def test_mirror_match_counts_seats_without_rotation(data, monkeypatch):
    """Seat 2 wins every game outright and seats 0 and 3 share none."""
    from src.ai.evaluation import mirror_match

    seen = []

    def fake_run_game(agents, data, seed=None):
        seen.append(len(agents))
        scores = [SimpleNamespace(player_id=p, total=10 * p) for p in range(4)]
        return SimpleNamespace(scores=scores, winner_ids=[2])

    monkeypatch.setattr(evaluation, "run_game", fake_run_game)
    result = mirror_match("greedy", n_games=5, data=data)
    assert seen == [4] * 5
    assert result["seat_win_rate"] == [0.0, 0.0, 1.0, 0.0]
    assert result["seat_mean_score"] == [0.0, 10.0, 20.0, 30.0]
    assert result["seat_low"][2] > 0.5 and result["seat_high"][0] < 0.5


def test_mirror_match_shares_one_agent_and_restores_epsilon(data):
    from src.ai.evaluation import mirror_match

    agent = RandomAgent(data, seed=0)
    agent._epsilon = 0.42
    result = mirror_match(agent, n_games=2, data=data)
    assert result["policy"] == "RandomAgent"
    assert sum(result["seat_win_rate"]) == pytest.approx(1.0)
    assert agent._epsilon == pytest.approx(0.42)


# ---------------------------------------------------------------------------
# Tie-breaks reseeded per evaluation game (requirement 14.3.8)
# ---------------------------------------------------------------------------

def test_evaluate_does_not_depend_on_agent_history(data):
    """The same agent scores the same on the same seeds whatever its generator did before."""
    agent = RandomAgent(data, seed=0)
    first = evaluate(agent, n_games=4, data=data)
    for _ in range(1000):
        agent._rng.random()
    second = evaluate(agent, n_games=4, data=data)
    assert first == second


def test_evaluate_restores_agent_generator(data):
    agent = RandomAgent(data, seed=0)
    agent._rng.random()
    before = agent._rng.getstate()
    evaluate(agent, n_games=2, data=data)
    assert agent._rng.getstate() == before


def test_mirror_match_agent_reproducible_and_returns_results(data):
    from src.ai.evaluation import mirror_match

    agent = RandomAgent(data, seed=0)
    first = mirror_match(agent, n_games=3, data=data)
    agent._rng.random()
    before = agent._rng.getstate()
    second = mirror_match(agent, n_games=3, data=data)
    assert agent._rng.getstate() == before
    assert len(second["results"]) == 3
    assert [r.scores for r in first["results"]] == [r.scores for r in second["results"]]
    assert first["seat_win_rate"] == second["seat_win_rate"]


def test_evaluate_first_game_offsets_seeds_and_seats(data, monkeypatch):
    seeds = []

    def fake_run_game(agents, data, seed=None):
        seeds.append(seed)
        scores = [SimpleNamespace(player_id=p, total=10) for p in range(4)]
        return SimpleNamespace(scores=scores, winner_ids=[1])

    monkeypatch.setattr(evaluation, "run_game", fake_run_game)
    result = evaluate(RandomAgent(data, seed=0), n_games=2, data=data, first_game=5)
    assert seeds == [eval_seed(5), eval_seed(6)]
    assert result["wins_by_seat"] == [0.0, 1.0, 0.0, 0.0]
