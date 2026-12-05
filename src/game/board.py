"""Board rotation, worker retrieval, and game setup.

Functions: rotate_board, retrieve_workers, setup_game, is_game_over.
All functions are pure (return new GameState, do not mutate input).

See requirements section 2.4.
"""

from __future__ import annotations

import copy
import random

from src.game.data_loader import CustomerToken, GameDataLoader
from src.game.state import GameState, PlayerState, Worker
from src.game.types import CheeseType, RESOURCE_ORDER, WorkerLocation


def rotate_board(state: GameState) -> GameState:
    """Increment rotation_index by 1 (mod 4); return a new GameState."""
    new = copy.deepcopy(state)
    new.rotation_index = (state.rotation_index + 1) % 4
    return new


def retrieve_workers(state: GameState) -> GameState:
    """Return any worker whose return_after_rotation equals current rotation_index.

    Called at the *start* of each turn before players act.
    Workers are returned to IN_HAND and their placement fields cleared.
    """
    new = copy.deepcopy(state)
    for player in new.players:
        for worker in player.workers:
            if (
                worker.location != WorkerLocation.IN_HAND
                and worker.return_after_rotation == new.rotation_index
            ):
                worker.location = WorkerLocation.IN_HAND
                worker.venue = None
                worker.space_id = None
                worker.return_after_rotation = None
    return new


def setup_game(data: GameDataLoader, seed: int | None = None) -> GameState:
    """Initialise a new GameState ready for turn 1.

    - Shuffles the 36-card order deck (reproducible with *seed*).
    - Assigns board IDs to 4 players randomly.
    - Draws the board orientation: which venue faces each player at the
      start (``rotation_index``) and which resource the Resource Tile shows
      each player (``resource_tile_orientation``), each uniform over 0 to 3.
      Fixing them would tie each seat to one starting venue and one set of
      starting resources in every game (requirement 14.7.4).
    - Distributes starting resources:
        * 2 of the resource to the player's left
        * 1 of the resource opposite the player
    """
    rng = random.Random(seed)

    # Shuffle order deck
    order_deck = list(data.order_cards)
    rng.shuffle(order_deck)

    # Assign board IDs randomly (boards 1–4, one per player)
    board_ids = [1, 2, 3, 4]
    rng.shuffle(board_ids)

    # Random board orientation (rulebook setup)
    resource_tile_orientation = rng.randrange(4)
    start_rotation = rng.randrange(4)

    # Shuffle customer token point values across regions
    tokens = list(data.customer_tokens)
    values = [(t.win_value, t.tie_value) for t in tokens]
    rng.shuffle(values)
    shuffled_tokens = [
        CustomerToken(
            region_id=t.region_id, region_name=t.region_name,
            win_value=v[0], tie_value=v[1],
        )
        for t, v in zip(tokens, values)
    ]

    # Build initial villes token holders (all unclaimed)
    region_names = [ct.region_name for ct in shuffled_tokens]
    villes_holders: dict[str, int | None] = {r: None for r in region_names}

    # Create players
    players: list[PlayerState] = []
    for pid in range(4):
        workers = [
            Worker(worker_id=i, cheese_type=ct)
            for i, ct in enumerate(CheeseType)
        ]
        player = PlayerState(
            player_id=pid,
            board_id=board_ids[pid],
            workers=workers,
        )

        # Starting resources, relative to the resource the tile shows this
        # player at the start (GameState.resource_facing, which includes the
        # starting rotation):
        # "Left" = one step clockwise from the player's facing resource
        # "Opposite" = two steps from facing
        facing_idx = (pid + resource_tile_orientation + start_rotation) % 4
        left_resource = RESOURCE_ORDER[(facing_idx + 1) % 4]
        opposite_resource = RESOURCE_ORDER[(facing_idx + 2) % 4]
        player.resources[left_resource] = 2
        player.resources[opposite_resource] = 1

        players.append(player)

    return GameState(
        rotation_index=start_rotation,
        turn_number=1,
        players=players,
        game_end_triggered=False,
        game_over=False,
        order_card_deck=order_deck,
        resource_tile_orientation=resource_tile_orientation,
        villes_customer_token_holders=villes_holders,
        customer_tokens=shuffled_tokens,
    )


def is_game_over(state: GameState) -> bool:
    """Return True if state.game_over is set."""
    return state.game_over
