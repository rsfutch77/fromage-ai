"""Self-play training loop for the afterstate Q-learning agent.

Functions: train(), train_for_sweep(), train_game(); evaluate() is re-exported from
``src.ai.evaluation``.

Value target
------------
``V(a')`` estimates the points a player still gains after afterstate ``a'``,
``final(pid) - partial(a')``, where ``final`` and ``partial`` are ``QAgent.final_value``
and ``QAgent.partial``: points under ``reward_mode: "score"``, the margin over
the opponents under ``"margin"``. Updates run after each game, newest
decision first, per player. The config key ``value_target`` picks the target:

``"monte_carlo"`` (default), every decision:
    target = final(pid) - partial(a'_t)

``"td0"``, bootstrapped on the next decision:
    last decision:   the Monte Carlo target above
    other decisions: target = (partial(s_{t+1}) - partial(a'_t))
                              + gamma * (max_a'' [partial(a'') + V(a'')] - partial(s_{t+1}))

``s_{t+1}`` is the state at the player's next decision. The TD(0) target
takes a max over 50 to 170 afterstate values with gamma 1, which picks the
most overestimated one each time; in the milestone 12 check runs V grew
without bound under it. Monte Carlo targets are a regression on observed
results and cannot run away like that (requirement 14.1.8).

Mean ``|V|`` of the chosen afterstates is logged as ``value_abs``; above
``VALUE_DIVERGENCE_BOUND`` training warns that V has diverged.

See requirements sections 11 and 14.1.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeRemainingColumn

from src.ai.evaluation import OPPONENTS, evaluate
from src.ai.q_agent import Decision, QAgent
from src.ai.value_health import VALUE_DIVERGENCE_BOUND
from src.game.board import retrieve_workers, setup_game
from src.game.scoring import ScoreBreakdown, score_game
from src.game.simulation import MAX_TURNS_PER_GAME, run_rotation

if TYPE_CHECKING:
    import multiprocessing

    from src.game.data_loader import GameDataLoader

__all__ = ["evaluate", "train", "train_for_sweep", "train_game", "value_target"]

logger = logging.getLogger(__name__)

EVAL_INTERVAL: int = 500
CHECKPOINT_INTERVAL: int = 1000
EVAL_GAMES: int = 100
VALUE_TARGETS: tuple[str, ...] = ("monte_carlo", "td0")


def train(
    n_games: int, data: "GameDataLoader", config_path: Path, seed: int | None = None,
) -> QAgent:
    """Train a QAgent via self-play for *n_games* games.

    One QAgent plays all four seats. Every ``eval_interval`` games it is
    evaluated against random and greedy opponents and a line is appended to
    the ``training_log`` path in the config (default
    ``output/training_log.jsonl``). Checkpoints go to ``models/`` every
    ``checkpoint_interval`` games and the final model to
    ``models/trained_agent.npz``. *seed* seeds the agent's exploration and
    tie-breaks, so the same seed and config reproduce the run.
    """
    config = json.loads(Path(config_path).read_text())

    model_save_dir = Path(config.get("model_save_dir", "models/"))
    eval_interval: int = int(config.get("eval_interval", EVAL_INTERVAL))
    eval_games: int = int(config.get("eval_games", EVAL_GAMES))
    checkpoint_interval: int = int(config.get("checkpoint_interval", CHECKPOINT_INTERVAL))

    # Build the agent and check the value target first: a config they reject
    # must not clear the previous run's log.
    agent = QAgent(data=data, config=config, seed=seed)
    target_mode = value_target(config)
    window = _Window()

    log_path = Path(config.get("training_log", "output/training_log.jsonl"))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    model_save_dir.mkdir(parents=True, exist_ok=True)
    log_path.write_text("", encoding="utf-8")

    progress_bar = Progress(
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeRemainingColumn(),
    )

    with progress_bar:
        task = progress_bar.add_task("training", total=n_games)

        for game_num in range(1, n_games + 1):
            train_game(agent, data, game_num, config, target_mode, window)

            if game_num % eval_interval == 0:
                entry = _log_entry(agent, game_num, window, eval_games, data)
                with log_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
                progress_bar.update(
                    task,
                    description=(
                        f"eps={agent._epsilon:.3f} | vs random {entry['win_rate']:.2f}"
                        f" | vs greedy {entry['win_rate_greedy']:.2f}"
                    ),
                )

            if game_num % checkpoint_interval == 0:
                agent.save(model_save_dir / f"checkpoint_{game_num}.npz")

            progress_bar.advance(task)

    agent.save(model_save_dir / "trained_agent.npz")
    return agent


def train_for_sweep(
    n_games: int,
    data: "GameDataLoader",
    config: dict,
    eval_interval: int = 500,
    eval_games: int = 50,
    progress_queue: "multiprocessing.Queue | None" = None,
    run_id: int = 0,
    seed: int | None = None,
) -> tuple[QAgent, list[dict]]:
    """Training loop for hyperparameter sweeps: no progress bar, checkpoints or log file.

    Returns ``(trained_agent, eval_log)`` where *eval_log* entries have the
    same schema as ``training_log.jsonl``. If *progress_queue* is given,
    ``("progress", run_id, game_num, n_games)`` is sent every ~2.5% of games
    and ``("done", run_id, n_games, n_games)`` at the end.
    """
    report_every = max(n_games // 40, 10)
    agent = QAgent(data=data, config=config, seed=seed)
    window = _Window()
    eval_log: list[dict] = []

    target_mode = value_target(config)

    for game_num in range(1, n_games + 1):
        train_game(agent, data, game_num, config, target_mode, window)

        if progress_queue is not None and game_num % report_every == 0:
            progress_queue.put(("progress", run_id, game_num, n_games))

        if game_num % eval_interval == 0:
            eval_log.append(_log_entry(agent, game_num, window, eval_games, data))

    if progress_queue is not None:
        progress_queue.put(("done", run_id, n_games, n_games))

    return agent, eval_log


def train_game(
    agent: QAgent,
    data: "GameDataLoader",
    game_num: int,
    config: dict,
    target_mode: str,
    window: "_Window | None" = None,
) -> None:
    """Play training game *game_num* (seed *game_num*) and apply its updates.

    Epsilon follows the config's schedule for that game. Every training loop
    plays its games through this function, so a replay with the same config
    and agent seed produces the same agents.
    """
    agent._epsilon = _epsilon_for(game_num, config)
    history, scores = _run_training_game(agent, data, seed=game_num)
    stats = _apply_updates(agent, history, scores, target_mode)
    if window is not None:
        window.add(scores, *stats)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _epsilon_for(game_num: int, config: dict) -> float:
    """Linear decay from epsilon_start to epsilon_end over epsilon_decay_games."""
    start = float(config.get("epsilon_start", 1.0))
    end = float(config.get("epsilon_end", 0.05))
    decay = max(int(config.get("epsilon_decay_games", 5000)), 1)
    progress = min((game_num - 1) / decay, 1.0)
    return start - progress * (start - end)


def _run_training_game(
    agent: QAgent,
    data: "GameDataLoader",
    seed: int | None = None,
) -> tuple[dict[int, list[Decision]], list[ScoreBreakdown]]:
    """Play one self-play game; return each player's decisions and the final scores."""
    state = setup_game(data, seed)
    history: dict[int, list[Decision]] = {pid: [] for pid in range(4)}
    turns = 0

    while not state.game_over and turns < MAX_TURNS_PER_GAME:
        state = retrieve_workers(state)
        for player_id in range(4):
            _action, state, decision = agent.decide(state, player_id)
            history[player_id].append(decision)
        state = run_rotation(state)
        turns += 1

    if turns >= MAX_TURNS_PER_GAME:
        logger.warning("Training game hit safety cap of %d turns", MAX_TURNS_PER_GAME)

    return history, score_game(state, data)


def value_target(config: dict) -> str:
    """The configured ``value_target``, checked against ``VALUE_TARGETS``."""
    mode = str(config.get("value_target", "monte_carlo"))
    if mode not in VALUE_TARGETS:
        raise ValueError(f"value_target must be one of {VALUE_TARGETS}, got {mode!r}")
    return mode


def _apply_updates(
    agent: QAgent,
    history: dict[int, list[Decision]],
    scores: list[ScoreBreakdown],
    target_mode: str = "monte_carlo",
) -> tuple[float, float]:
    """Apply the value updates for one game, newest decision first.

    Returns ``(mean |TD error|, mean |V| of the chosen afterstates)``, both
    measured before each update.
    """
    finals = {pid: agent.final_value(scores, pid) for pid in history}
    errors: list[float] = []
    values: list[float] = []

    for pid, decisions in history.items():
        for t in range(len(decisions) - 1, -1, -1):
            d = decisions[t]
            if target_mode == "monte_carlo" or t == len(decisions) - 1:
                target = finals[pid] - d.chosen_partial
            else:
                nxt = decisions[t + 1]
                best = float(np.max(agent.move_scores(nxt.features, nxt.partials)))
                target = (nxt.pre_partial - d.chosen_partial) + agent.gamma * (best - nxt.pre_partial)
            values.append(abs(agent.value(d.chosen_features)))
            errors.append(abs(agent.update_value(d.chosen_features, target)))

    return _mean(errors), _mean(values)


class _Window:
    """Per-game mean scores, TD errors and |V| since the last evaluation."""

    def __init__(self) -> None:
        self.scores: list[float] = []
        self.td_errors: list[float] = []
        self.value_abs: list[float] = []

    def add(self, scores: list[ScoreBreakdown], td_error: float, value_abs: float) -> None:
        self.scores.append(sum(s.total for s in scores) / len(scores))
        self.td_errors.append(td_error)
        self.value_abs.append(value_abs)

    def clear(self) -> None:
        self.scores.clear()
        self.td_errors.clear()
        self.value_abs.clear()


def _log_entry(
    agent: QAgent,
    game_num: int,
    window: _Window,
    eval_games: int,
    data: "GameDataLoader",
) -> dict:
    """Evaluate against every opponent type and build one training-log line.

    Keys without a suffix are against random opponents (the schema the
    learning charts read); ``_greedy`` keys are against greedy opponents.
    """
    entry: dict = {
        "game": game_num,
        "epsilon": round(agent._epsilon, 4),
        "mean_score": round(_mean(window.scores), 2),
        "std_score": round(_std(window.scores), 2),
        "td_error": round(_mean(window.td_errors), 4),
        "value_abs": round(_mean(window.value_abs), 2),
        "eval_games": eval_games,
    }
    if entry["value_abs"] > VALUE_DIVERGENCE_BOUND:
        logger.warning(
            "Game %d: mean |V| is %.0f, above %.0f. The value function has diverged.",
            game_num, entry["value_abs"], VALUE_DIVERGENCE_BOUND,
        )
    for opponent in OPPONENTS:
        result = evaluate(agent, eval_games, data, opponent=opponent)
        suffix = "" if opponent == "random" else f"_{opponent}"
        entry[f"win_rate{suffix}"] = round(result["win_rate"], 4)
        entry[f"win_rate_low{suffix}"] = round(result["win_rate_low"], 4)
        entry[f"win_rate_high{suffix}"] = round(result["win_rate_high"], 4)
        entry[f"pp_delta{suffix}"] = round(result["mean_pp_delta"], 2)
    window.clear()
    return entry


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: list[float]) -> float:
    """Population standard deviation of *values*."""
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))
