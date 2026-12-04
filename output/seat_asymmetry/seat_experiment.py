"""Seat asymmetry experiment (requirement 14.7.4).

One policy plays all four seats. Five arms on the same held-out seeds:

- A: the engine as it is, seats act 0, 1, 2, 3. `setup_game` now draws both
  orientations per game, so A matches E; the A to E logs predate that and
  were run with both fixed at 0. `*_random_setup.log` is arm A afterwards.
- B: the starting rotation_index is drawn per game (0 to 3); seats act 0 to 3.
- C: rotation_index starts at 0; the acting order is shuffled every rotation.
- D: the resource tile orientation is drawn per game (setup fixes it at 0),
  with starting resources recomputed from it; rotation_index starts at 0.
- E: both the resource tile orientation and the starting rotation_index are
  drawn per game: the fully random setup the rulebook notes describe.

If seat is decided by the starting venue, B flattens the per-seat win rate
and the per-starting-venue win rate stays uneven; C leaves the seat effect
in place. If acting order decides it, C flattens it instead.

Usage (from the project root):

    PYTHONPATH=. python output/seat_asymmetry/seat_experiment.py POLICY ARM N_GAMES
"""

import json
import random
import sys
from collections import Counter

from src.ai.evaluation import EVAL_SEED_BASE, make_opponent, wilson_interval
from src.game.board import retrieve_workers, setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_turn
from src.game.scoring import score_game, winner
from src.game.simulation import MAX_TURNS_PER_GAME, run_rotation
from src.game.types import RESOURCE_ORDER, ResourceType, VENUE_ORDER

policy, arm, n_games = sys.argv[1], sys.argv[2], int(sys.argv[3])


def _randomise_resource_tile(state, orientation: int) -> None:
    """Set the resource tile orientation and redo starting resources as setup_game does."""
    state.resource_tile_orientation = orientation
    for player in state.players:
        player.resources = {r: 0 for r in ResourceType}
        facing_idx = (player.player_id + orientation) % 4
        player.resources[RESOURCE_ORDER[(facing_idx + 1) % 4]] = 2
        player.resources[RESOURCE_ORDER[(facing_idx + 2) % 4]] = 1

data = GameDataLoader()

seat_wins = [0.0] * 4
venue_wins: Counter = Counter()
venue_games: Counter = Counter()
seat_scores = [0.0] * 4
venue_scores: Counter = Counter()
lengths: Counter = Counter()
double_wins: Counter = Counter()   # keyed by the resource a seat starts with two of
double_games: Counter = Counter()

for i in range(n_games):
    seed = EVAL_SEED_BASE + i
    arm_rng = random.Random(seed * 7 + 3)
    agents = [make_opponent(policy, data, seed * 10 + j) for j in range(4)]
    state = setup_game(data, seed)
    if arm in ("D", "E"):
        _randomise_resource_tile(state, arm_rng.randrange(4))
    if arm in ("B", "E"):
        state.rotation_index = arm_rng.randrange(4)
    start_venue = [state.venue_facing(pid).name for pid in range(4)]
    double = [
        RESOURCE_ORDER[(pid + state.resource_tile_orientation + 1) % 4].name for pid in range(4)
    ]

    turns = 0
    while not state.game_over and turns < MAX_TURNS_PER_GAME:
        state = retrieve_workers(state)
        order = [0, 1, 2, 3]
        if arm == "C":
            arm_rng.shuffle(order)
        for pid in order:
            state = apply_turn(state, pid, agents[pid].choose_action(state, pid), data)
        state = run_rotation(state)
        turns += 1
    lengths[turns] += 1

    scores = score_game(state, data)
    winners = winner(scores)
    for s in scores:
        seat_scores[s.player_id] += s.total
        venue_scores[start_venue[s.player_id]] += s.total
        venue_games[start_venue[s.player_id]] += 1
        double_games[double[s.player_id]] += 1
    for pid in winners:
        seat_wins[pid] += 1.0 / len(winners)
        venue_wins[start_venue[pid]] += 1.0 / len(winners)
        double_wins[double[pid]] += 1.0 / len(winners)


def fmt(wins: float, n: int) -> str:
    lo, hi = wilson_interval(wins, n)
    return f"{wins / n:.3f} ({lo:.3f} to {hi:.3f})"


print(f"policy={policy} arm={arm} games={n_games}")
for pid in range(4):
    print(f"  seat {pid}: win {fmt(seat_wins[pid], n_games)}  mean score {seat_scores[pid] / n_games:.1f}")
for venue in [v.name for v in VENUE_ORDER]:
    n = venue_games[venue]
    print(f"  start {venue:<10}: win {fmt(venue_wins[venue], n)}  mean score {venue_scores[venue] / n:.1f}  (n={n})")
for res in [r.name for r in RESOURCE_ORDER]:
    n = double_games[res]
    print(f"  starts with 2 {res:<9}: win {fmt(double_wins[res], n)}  (n={n})")
print(f"  game length in rotations: {dict(sorted(lengths.items()))}")
summary = {
    "policy": policy, "arm": arm, "games": n_games,
    "seat_win": [w / n_games for w in seat_wins],
    "venue_win": {v: venue_wins[v] / venue_games[v] for v in venue_games},
    "double_win": {r: double_wins[r] / double_games[r] for r in double_games},
    "lengths": dict(sorted(lengths.items())),
}
print("JSON " + json.dumps(summary))
