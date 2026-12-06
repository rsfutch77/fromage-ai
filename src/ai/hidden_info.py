"""What an agent may know when it previews a move (requirement 14.1.9).

Agents value a move by simulating it with ``apply_turn``. Run on the real
state, a move that gathers Orders (or triggers a Greenhouse that grants an
order card) draws the real top of ``order_card_deck``, so the preview would
know which cards the draw gives. A player may know which cards are left, by
counting, but not their order. ``preview_state`` gives agents a copy of the
state whose deck holds the same cards in an order drawn from the agent's own
generator, so a preview draws cards the player could expect, not the ones
the deck will deal. The cards are put in a fixed order before they are
shuffled, so the preview depends on which cards are left and on the
generator, never on the real order. The real game state is never changed.
"""

from __future__ import annotations

import dataclasses
import random

from src.game.state import GameState


def preview_state(state: GameState, rng: random.Random) -> GameState:
    """A view of *state* with the order card deck in an order drawn from *rng*."""
    if len(state.order_card_deck) < 2:
        return state
    deck = sorted(state.order_card_deck, key=lambda card: (card.cheese_type.value, card.age.value))
    rng.shuffle(deck)
    return dataclasses.replace(state, order_card_deck=deck)
