"""Move previews do not know the order card deck's order. Requirement 14.1.9."""

from __future__ import annotations

import dataclasses
import random
from collections import Counter

import numpy as np
import pytest

from src.ai.greedy_agent import GreedyAgent
from src.ai.hidden_info import preview_state
from src.ai.q_agent import QAgent
from src.ai.random_agent import RandomAgent
from src.game.actions import all_legal_turn_actions
from src.game.board import retrieve_workers, setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_turn
from src.game.scoring import partial_score


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


@pytest.fixture(scope="module")
def state(data):
    """Player 2's first turn in game 5, where some moves draw orders and complete one."""
    s = retrieve_workers(setup_game(data, 5))
    for pid in range(2):
        s = apply_turn(s, pid, RandomAgent(data=data, seed=50 + pid).choose_action(s, pid), data)
    return s


def _redealt(state, seed: int):
    deck = list(state.order_card_deck)
    random.Random(seed).shuffle(deck)
    return dataclasses.replace(state, order_card_deck=deck)


def _cards(deck) -> Counter:
    return Counter((c.cheese_type, c.age) for c in deck)


def test_the_state_has_moves_whose_result_depends_on_the_deck(data, state):
    """Precondition: on the real state, some moves score differently under another deck order."""
    other = _redealt(state, 1)
    legal = all_legal_turn_actions(state, 2, data)
    differs = [a for a in legal
               if partial_score(apply_turn(state, 2, a, data), 2, data)
               != partial_score(apply_turn(other, 2, a, data), 2, data)]
    assert differs


def test_preview_state_keeps_the_cards_and_leaves_the_state_alone(state):
    before = list(state.order_card_deck)
    view = preview_state(state, random.Random(0))
    assert _cards(view.order_card_deck) == _cards(before)
    assert state.order_card_deck == before


def test_preview_state_ignores_the_real_order(state):
    a = preview_state(state, random.Random(3))
    b = preview_state(_redealt(state, 1), random.Random(3))
    assert a.order_card_deck == b.order_card_deck


def test_greedy_gains_do_not_depend_on_deck_order(data, state):
    _legal, gains = GreedyAgent(data, seed=4).move_gains(state, 2)
    _legal, other = GreedyAgent(data, seed=4).move_gains(_redealt(state, 1), 2)
    assert gains == other


def test_qagent_decision_does_not_depend_on_deck_order(data, state):
    config = {"epsilon_start": 0.0, "alpha": 0.1, "gamma": 1.0, "use_network_approx": False}
    agents = [QAgent(data=data, config=config, seed=4) for _ in range(2)]
    for agent in agents:
        agent._weights = np.random.default_rng(11).normal(0, 1, agent._weights.shape)
    action, after, decision = agents[0].decide(state, 2)
    other_state = _redealt(state, 1)
    other_action, other_after, other_decision = agents[1].decide(other_state, 2)

    assert action == other_action
    np.testing.assert_array_equal(decision.features, other_decision.features)
    np.testing.assert_array_equal(decision.partials, other_decision.partials)
    # The game itself goes on with the real deck.
    assert after.order_card_deck == apply_turn(state, 2, action, data).order_card_deck
    assert other_after.order_card_deck == apply_turn(other_state, 2, action, data).order_card_deck
