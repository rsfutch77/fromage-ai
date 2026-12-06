"""Win rate over the first games of a training run, finer than the training log.

The training log evaluates every ``eval_interval`` games (500 by default),
which says little about how fast the agent learns. ``save_snapshots``
replays the start of a run with the same config and agent seed, through the
same ``train_game`` step as ``train``, and saves the agent at game 0 and
every *every* games. Evaluation shares no random state with training
(14.3.8), so these are the run's own agents, and snapshot N matches the
run's ``checkpoint_N.npz``. ``evaluate_snapshots`` evaluates each snapshot
against random and greedy opponents in parallel worker processes and
returns lines with the training log's win-rate keys.

An untrained agent plays as ``GreedyAgent`` does (14.1.7), so game 0 shows
greedy's level: about 0.86 against random and about 0.25 against greedy.
"""

from __future__ import annotations

import json
import multiprocessing
import os
from pathlib import Path

from src.ai.evaluation import OPPONENTS, evaluate
from src.ai.q_agent import QAgent
from src.ai.training import train_game, value_target
from src.game.data_loader import GameDataLoader

_BLAS_THREAD_VARS: tuple[str, ...] = (
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
)

_worker_data: GameDataLoader | None = None


def snapshot_path(out_dir: Path, game: int) -> Path:
    """Where the snapshot after *game* training games is saved."""
    return Path(out_dir) / f"snapshot_{game}.npz"


def save_snapshots(
    config: dict, seed: int | None, n_games: int, every: int, out_dir: Path,
    data: GameDataLoader | None = None,
) -> list[Path]:
    """Replay the first *n_games* training games and save the agent every *every* games.

    Saves after game 0 (untrained) and after every multiple of *every* up to
    *n_games*. Returns the paths in game order.
    """
    if every <= 0:
        raise ValueError(f"every must be positive, got {every}")
    data = data or GameDataLoader()
    target_mode = value_target(config)
    agent = QAgent(data=data, config=config, seed=seed)
    paths = [snapshot_path(out_dir, 0)]
    agent.save(paths[0])
    for game_num in range(1, n_games + 1):
        train_game(agent, data, game_num, config, target_mode)
        if game_num % every == 0:
            paths.append(snapshot_path(out_dir, game_num))
            agent.save(paths[-1])
    return paths


def evaluate_snapshots(paths: list[Path], eval_games: int, workers: int) -> list[dict]:
    """Evaluate each snapshot against every opponent type, in *workers* processes.

    Returns one dict per snapshot, in game order, with ``game``,
    ``eval_games`` and the training log's keys: ``win_rate``,
    ``win_rate_low``, ``win_rate_high`` against random and the same with a
    ``_greedy`` suffix against greedy.
    """
    tasks = [(str(p), _game_of(Path(p)), opponent, eval_games) for p in paths for opponent in OPPONENTS]
    # Spawned workers import numpy after the thread limit is set.
    for var in _BLAS_THREAD_VARS:
        os.environ[var] = "1"
    context = multiprocessing.get_context("spawn")
    with context.Pool(processes=max(1, workers), initializer=_init_worker) as pool:
        results = pool.map(_evaluate_one, tasks)

    entries: dict[int, dict] = {}
    for game, opponent, result in results:
        entry = entries.setdefault(game, {"game": game, "eval_games": eval_games})
        suffix = "" if opponent == "random" else f"_{opponent}"
        for key in ("win_rate", "win_rate_low", "win_rate_high"):
            entry[f"{key}{suffix}"] = round(result[key], 4)
    return [entries[g] for g in sorted(entries)]


def write_curve(entries: list[dict], path: Path) -> None:
    """Write *entries* as JSON lines."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")


def _game_of(path: Path) -> int:
    return int(path.stem.rsplit("_", 1)[1])


def _init_worker() -> None:
    global _worker_data  # noqa: PLW0603
    _worker_data = GameDataLoader()


def _evaluate_one(task: tuple[str, int, str, int]) -> tuple[int, str, dict]:
    path, game, opponent, eval_games = task
    data = _worker_data or GameDataLoader()
    agent = QAgent.load(Path(path), data)
    return game, opponent, evaluate(agent, eval_games, data, opponent=opponent)
