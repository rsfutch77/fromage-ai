"""Health of a trained value function: ok, dead or diverged. Requirement 14.6.2.

A run whose value function has stopped working can still report a falling
TD error, which reads as convergence. This module checks the value function
directly on one probe game:

- ``diverged``: a parameter is not finite, or mean ``|V|`` of the chosen
  afterstates is above ``VALUE_DIVERGENCE_BOUND`` (final scores stay well
  under 200, so a points-remaining estimate that large is meaningless).
- ``dead``: ``V`` gives every move from a state the same value at every
  probed decision, or (network) no first-layer unit is active on any probed
  afterstate. The agent then plays as the greedy agent with arbitrary ties.
- ``ok``: neither.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from src.ai.evaluation import EVAL_SEED_BASE
from src.game.board import retrieve_workers, setup_game
from src.game.simulation import run_rotation

if TYPE_CHECKING:
    from src.ai.q_agent import QAgent
    from src.game.data_loader import GameDataLoader

HEALTH_OK: str = "ok"
HEALTH_DEAD: str = "dead"
HEALTH_DIVERGED: str = "diverged"
VALUE_DIVERGENCE_BOUND: float = 1000.0
# One seed below the evaluation range: never a training seed, never an evaluation game.
PROBE_SEED: int = EVAL_SEED_BASE - 1
_DEAD_SPREAD: float = 1e-6
_PROBE_ROTATIONS: int = 6


def value_health(agent: QAgent, data: GameDataLoader, seed: int = PROBE_SEED) -> dict:
    """Probe *agent* on one game and return its health.

    Returns ``{"status", "value_abs", "value_spread", "active_units"}``:
    mean ``|V|`` of the chosen afterstates, the largest spread of ``V``
    across the moves of one decision, and the fraction of first-layer units
    active on some probed afterstate (``None`` for the linear model).
    """
    params = agent.parameters()
    if not all(np.all(np.isfinite(p)) for p in params.values()):
        return _result(HEALTH_DIVERGED, float("inf"), float("inf"), None)

    value_abs, spread, active = _probe(agent, data, seed)
    active_fraction = None if active is None else float(np.mean(active))

    if value_abs > VALUE_DIVERGENCE_BOUND:
        status = HEALTH_DIVERGED
    elif spread < _DEAD_SPREAD or active_fraction == 0.0:
        status = HEALTH_DEAD
    else:
        status = HEALTH_OK
    return _result(status, value_abs, spread, active_fraction)


def _probe(agent: QAgent, data: GameDataLoader, seed: int) -> tuple[float, float, np.ndarray | None]:
    """Play a few rotations with *agent* in every seat at epsilon 0."""
    saved_epsilon = agent._epsilon
    agent._epsilon = 0.0
    chosen_abs: list[float] = []
    spread = 0.0
    active: np.ndarray | None = None
    try:
        state = setup_game(data, seed)
        for _ in range(_PROBE_ROTATIONS):
            if state.game_over:
                break
            state = retrieve_workers(state)
            for pid in range(len(state.players)):
                _action, state, decision = agent.decide(state, pid)
                values = agent.values(decision.features)
                chosen_abs.append(abs(float(values[decision.chosen])))
                spread = max(spread, float(values.max() - values.min()))
                if agent.uses_network:
                    hit = agent.first_layer_active(decision.features)
                    active = hit if active is None else (active | hit)
            state = run_rotation(state)
    finally:
        agent._epsilon = saved_epsilon
    return float(np.mean(chosen_abs)) if chosen_abs else 0.0, spread, active


def _result(status: str, value_abs: float, spread: float, active: float | None) -> dict:
    return {"status": status, "value_abs": value_abs, "value_spread": spread, "active_units": active}
