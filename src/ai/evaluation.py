"""Evaluation of an agent against fixed opponents, with honest statistics.

- Seeds come from ``EVAL_SEED_BASE`` upwards. Training uses seeds 1..N, so
  evaluation games are never games the agent trained on. The same seeds are
  used at every checkpoint, so checkpoints are compared on common random
  numbers.
- The evaluated agent rotates through the four seats, game ``i`` in seat
  ``i % 4``, so a seat advantage cannot pass for skill.
- The evaluated agent's tie-break generator (``_rng``) is reseeded from the
  game seed at the start of each game and restored afterwards, so a model
  scores the same on the same seeds whatever it played before, and
  evaluation leaves training untouched.
- A shared win counts as ``1 / number of winners``.
- Every win rate carries a Wilson 95% interval. An equal player wins 0.25.

``mirror_match`` plays one policy in all four seats without rotation, which
measures the seat advantage itself (requirement 14.7.3).

See requirement 14.3.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from typing import TYPE_CHECKING, Iterator

from src.ai.greedy_agent import GreedyAgent
from src.ai.random_agent import RandomAgent
from src.game.simulation import run_game

if TYPE_CHECKING:
    from src.ai.agent import Agent
    from src.game.data_loader import GameDataLoader

EVAL_SEED_BASE: int = 1_000_000
EQUAL_SHARE: float = 0.25
OPPONENTS: tuple[str, ...] = ("random", "greedy")
_Z95: float = 1.959964


def wilson_interval(successes: float, n: int, z: float = _Z95) -> tuple[float, float]:
    """Wilson score interval for a proportion. Stays inside [0, 1] at 0 and n."""
    if n <= 0:
        return 0.0, 1.0
    p = successes / n
    z2 = z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = (z / (1 + z2 / n)) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return max(0.0, centre - half), min(1.0, centre + half)


def eval_seed(game_index: int) -> int:
    """Game seed for evaluation game *game_index*."""
    return EVAL_SEED_BASE + game_index


def seat_for(game_index: int) -> int:
    """Seat the evaluated agent takes in evaluation game *game_index*."""
    return game_index % 4


def make_opponent(kind: str, data: GameDataLoader, seed: int) -> Agent:
    """Build one opponent of type *kind* (``"random"`` or ``"greedy"``)."""
    if kind == "random":
        return RandomAgent(data=data, seed=seed)
    if kind == "greedy":
        return GreedyAgent(data=data, seed=seed)
    raise ValueError(f"Unknown opponent type {kind!r}; expected one of {OPPONENTS}")


def evaluate(
    agent: Agent,
    n_games: int,
    data: GameDataLoader,
    opponent: str = "random",
    first_game: int = 0,
) -> dict:
    """Play *agent* against three *opponent* agents over *n_games* games.

    The games are evaluation games ``first_game`` to ``first_game + n_games - 1``
    (seeds, seats and opponents all follow the game index).

    An agent with an ``_epsilon`` attribute plays greedily (epsilon 0) for
    the duration, and one with a ``_rng`` generator has it reseeded from each
    game's seed; both are restored afterwards.

    Returns::

        {
            "opponent": str,
            "n_games": int,
            "win_rate": float,          # shared wins split
            "win_rate_low": float,      # Wilson 95%
            "win_rate_high": float,
            "mean_pp": float,           # evaluated agent's mean total
            "mean_pp_delta": float,     # minus the opponents' mean total
            "mean_pp_delta_vs_random": float,  # same value, kept for older callers
            "wins_by_seat": list[float],
        }
    """
    wins = 0.0
    wins_by_seat = [0.0, 0.0, 0.0, 0.0]
    total_pp = 0.0
    total_opp_pp = 0.0

    with _evaluation_mode(agent):
        for i in range(first_game, first_game + n_games):
            seed = eval_seed(i)
            seat = seat_for(i)
            _reseed(agent, seed)
            agents: list[Agent] = [
                make_opponent(opponent, data, seed * 10 + j) for j in range(3)
            ]
            agents.insert(seat, agent)
            result = run_game(agents, data, seed=seed)

            if seat in result.winner_ids:
                share = 1.0 / len(result.winner_ids)
                wins += share
                wins_by_seat[seat] += share
            own = next(s for s in result.scores if s.player_id == seat)
            others = [s.total for s in result.scores if s.player_id != seat]
            total_pp += own.total
            total_opp_pp += sum(others) / len(others)

    n = max(n_games, 1)
    low, high = wilson_interval(wins, n_games)
    delta = (total_pp - total_opp_pp) / n
    return {
        "opponent": opponent,
        "n_games": n_games,
        "win_rate": wins / n,
        "win_rate_low": low,
        "win_rate_high": high,
        "mean_pp": total_pp / n,
        "mean_pp_delta": delta,
        "mean_pp_delta_vs_random": delta,
        "wins_by_seat": wins_by_seat,
    }


def mirror_match(policy: str | Agent, n_games: int, data: GameDataLoader) -> dict:
    """Play one policy in all four seats, seats fixed, and report each seat's win rate.

    *policy* is ``"random"``, ``"greedy"`` or an agent object, which then
    plays every seat at epsilon 0 with its tie-breaks reseeded per game, as
    in ``evaluate``. A seat with no advantage wins 0.25.

    Returns ``{"policy", "n_games", "seat_win_rate", "seat_low", "seat_high",
    "seat_mean_score", "results"}``, each list but ``results`` (the games'
    results) indexed by seat.
    """
    results = []
    shared = None if isinstance(policy, str) else policy
    with _evaluation_mode(shared):
        for i in range(n_games):
            seed = eval_seed(i)
            if shared is None:
                agents = [make_opponent(policy, data, seed * 10 + j) for j in range(4)]
            else:
                _reseed(shared, seed)
                agents = [shared] * 4
            results.append(run_game(agents, data, seed=seed))

    n = max(n_games, 1)
    rates = seat_win_rates(results)
    scores = [0.0] * 4
    for result in results:
        for s in result.scores:
            scores[s.player_id] += s.total
    intervals = [wilson_interval(r * n_games, n_games) for r in rates]
    return {
        "policy": policy if isinstance(policy, str) else type(policy).__name__,
        "n_games": n_games,
        "seat_win_rate": rates,
        "seat_low": [lo for lo, _hi in intervals],
        "seat_high": [hi for _lo, hi in intervals],
        "seat_mean_score": [s / n for s in scores],
        "results": results,
    }


def seat_win_rates(results: list) -> list[float]:
    """Each seat's share of wins over game results, a shared win split evenly."""
    wins = [0.0] * 4
    for result in results:
        for pid in result.winner_ids:
            wins[pid] += 1.0 / len(result.winner_ids)
    return [w / max(len(results), 1) for w in wins]


def _reseed(agent: Agent, seed: int) -> None:
    """Reseed an agent's tie-break generator, if it has one, from a game seed."""
    rng = getattr(agent, "_rng", None)
    if rng is not None:
        rng.seed(seed)


@contextmanager
def _evaluation_mode(agent: Agent | None) -> Iterator[None]:
    """Set an agent's ``_epsilon`` to 0 for the block; restore it and its ``_rng`` state after."""
    if agent is None:
        yield
        return
    rng = getattr(agent, "_rng", None)
    saved_rng = rng.getstate() if rng is not None else None
    has_epsilon = hasattr(agent, "_epsilon")
    saved_epsilon = agent._epsilon if has_epsilon else None
    if has_epsilon:
        agent._epsilon = 0.0
    try:
        yield
    finally:
        if has_epsilon:
            agent._epsilon = saved_epsilon
        if rng is not None:
            rng.setstate(saved_rng)
