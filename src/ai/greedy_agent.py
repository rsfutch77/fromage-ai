"""One-ply greedy reference agent.

Plays the legal move that banks the most points this turn, measured by
``partial_score`` (Festival, Fromagerie, Bistro, Orders, Fruit). Ties, which
include every move that banks nothing, are broken uniformly at random.
Moves are simulated on ``preview_state``, so a move that draws order cards
is judged on cards the player could expect, not on the real top of the deck
(14.1.9).

It looks no further than the current move, so Villes, headquarters and the
unused-resource deduction never enter its choice. It is the fixed anchor a
trained agent is measured against: beating random play proves little, and
beating greedy shows the agent learned something beyond immediate points.

See requirement 14.2.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from src.ai.agent import Agent
from src.ai.hidden_info import preview_state
from src.game.actions import TurnAction, all_legal_turn_actions
from src.game.engine import apply_turn
from src.game.scoring import partial_score

if TYPE_CHECKING:
    from src.game.data_loader import GameDataLoader
    from src.game.state import GameState


class GreedyAgent(Agent):
    """Maximises the partial score gained this turn; random among ties."""

    def __init__(self, data: GameDataLoader, seed: int | None = None) -> None:
        self._data = data
        self._rng = random.Random(seed)

    def move_gains(self, state: GameState, player_id: int) -> tuple[list[TurnAction], list[int]]:
        """Return the legal moves and the partial score each one ends on."""
        legal = all_legal_turn_actions(state, player_id, self._data) or [TurnAction()]
        view = preview_state(state, self._rng)
        gains = [
            partial_score(apply_turn(view, player_id, a, self._data), player_id, self._data)
            for a in legal
        ]
        return legal, gains

    def choose_action(self, state: GameState, player_id: int) -> TurnAction:
        legal, gains = self.move_gains(state, player_id)
        best = max(gains)
        return self._rng.choice([a for a, g in zip(legal, gains) if g == best])
