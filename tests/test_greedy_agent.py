"""Tests for GreedyAgent. See requirement 14.2."""

import pytest

from src.ai.greedy_agent import GreedyAgent
from src.game.actions import all_legal_turn_actions
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_turn
from src.game.scoring import partial_score
from src.game.simulation import run_game


@pytest.fixture(scope="module")
def data():
    return GameDataLoader()


@pytest.fixture(scope="module")
def state(data):
    return setup_game(data, seed=7)


def test_choose_action_is_legal(data, state):
    agent = GreedyAgent(data, seed=0)
    assert agent.choose_action(state, 0) in all_legal_turn_actions(state, 0, data)


def test_choice_has_maximal_gain(data, state):
    """No legal move ends on a higher partial score than the one chosen."""
    agent = GreedyAgent(data, seed=0)
    _legal, gains = agent.move_gains(state, 0)
    chosen = agent.choose_action(state, 0)
    assert partial_score(apply_turn(state, 0, chosen, data), 0, data) == max(gains)


def test_reproducible_for_fixed_seed(data, state):
    a = GreedyAgent(data, seed=42)
    b = GreedyAgent(data, seed=42)
    assert [a.choose_action(state, p) for p in range(4)] == [b.choose_action(state, p) for p in range(4)]


def test_plays_a_whole_game(data):
    result = run_game([GreedyAgent(data, seed=i) for i in range(4)], data, seed=3)
    assert len(result.scores) == 4
    assert result.winner_ids
