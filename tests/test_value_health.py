"""Tests for src/ai/value_health.py. Requirement 14.6.2."""

from __future__ import annotations

import numpy as np
import pytest

from src.ai.q_agent import QAgent
from src.ai.value_health import HEALTH_DEAD, HEALTH_DIVERGED, HEALTH_OK, value_health
from src.game.data_loader import GameDataLoader

LINEAR = {"epsilon_start": 0.3, "use_network_approx": False}
NETWORK = {"epsilon_start": 0.3, "use_network_approx": True}


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def test_untrained_linear_agent_is_dead(data: GameDataLoader) -> None:
    """Zero weights give every move the same value."""
    assert value_health(QAgent(data=data, config=LINEAR, seed=0), data)["status"] == HEALTH_DEAD


def test_varied_linear_agent_is_ok(data: GameDataLoader) -> None:
    agent = QAgent(data=data, config=LINEAR, seed=0)
    agent._weights = np.random.default_rng(1).normal(0, 0.1, agent._weights.shape)
    result = value_health(agent, data)
    assert result["status"] == HEALTH_OK
    assert result["active_units"] is None
    assert agent._epsilon == 0.3


def test_huge_values_are_diverged(data: GameDataLoader) -> None:
    agent = QAgent(data=data, config=LINEAR, seed=0)
    agent._weights = np.random.default_rng(1).normal(0, 1, agent._weights.shape)
    agent._bias = 1e6
    assert value_health(agent, data)["status"] == HEALTH_DIVERGED


def test_non_finite_weights_are_diverged(data: GameDataLoader) -> None:
    agent = QAgent(data=data, config=LINEAR, seed=0)
    agent._weights[0] = np.nan
    assert value_health(agent, data)["status"] == HEALTH_DIVERGED


def test_network_with_no_active_units_is_dead(data: GameDataLoader) -> None:
    agent = QAgent(data=data, config=NETWORK, seed=0)
    agent._params["W1"] = np.zeros_like(agent._params["W1"])
    agent._params["b1"] = np.full_like(agent._params["b1"], -1.0)
    result = value_health(agent, data)
    assert result["status"] == HEALTH_DEAD
    assert result["active_units"] == 0.0


def test_fresh_network_is_ok(data: GameDataLoader) -> None:
    result = value_health(QAgent(data=data, config=NETWORK, seed=0), data)
    assert result["status"] == HEALTH_OK
    assert 0.0 < result["active_units"] <= 1.0
