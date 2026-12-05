"""Parallel hyperparameter sweep for Q-learning agent training.

Runs short training runs in parallel, one per (setting, repeat), where the
settings are the Cartesian product of the grid in the sweep config. Each run
ends with a final evaluation against greedy and against random opponents
and a value-function health check (``src.ai.value_health``). Settings are
ranked by the median win rate against greedy across their repeats; see
``src.analysis.sweep_stats`` for the ranking statistics.

Outputs in ``out_dir`` (default ``output/``):

- ``sweep_results.csv``: one row per run
- ``sweep_summary.csv``: one row per setting, ranked
- ``sweep_importance.csv``: permutation test per swept parameter

Usage::

    python -m src.sweep --config config/sweep_config.json --seed 42
    python -m src.sweep --dry-run

See Milestone 11 and requirements 14.5 in plans1_project/.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import logging
import multiprocessing
import os
import threading
import time
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn, TimeRemainingColumn
from rich.table import Table

from src.ai.training import evaluate, train_for_sweep
from src.ai.value_health import value_health
from src.analysis.sweep_stats import aggregate_results, permutation_importance, rank_runs
from src.game.data_loader import GameDataLoader

console = Console()
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Sentinel value to signal the progress reader thread to stop.
_POISON = None
# BLAS thread variables set to 1 for every worker (requirement 14.5.4).
_BLAS_THREAD_VARS: tuple[str, ...] = (
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
)


def default_workers() -> int:
    """All logical cores but one."""
    return max(1, (os.cpu_count() or 2) - 1)


# ---------------------------------------------------------------------------
# Grid expansion
# ---------------------------------------------------------------------------

def expand_grid(grid: dict[str, list]) -> list[dict]:
    """Return the Cartesian product of *grid* values as a list of dicts.

    >>> expand_grid({"a": [1, 2], "b": [3, 4]})
    [{'a': 1, 'b': 3}, {'a': 1, 'b': 4}, {'a': 2, 'b': 3}, {'a': 2, 'b': 4}]
    """
    keys = list(grid.keys())
    combos = list(itertools.product(*[grid[k] for k in keys]))
    return [dict(zip(keys, combo)) for combo in combos]


# ---------------------------------------------------------------------------
# Single-run worker (must be a top-level function for pickling)
# ---------------------------------------------------------------------------

# Module-level ref set by each worker process via the Pool initializer.
_progress_queue: multiprocessing.Queue | None = None


def _pool_init(queue: multiprocessing.Queue) -> None:
    """Initializer called once per worker process to store the shared queue."""
    global _progress_queue  # noqa: PLW0603
    _progress_queue = queue


def _run_single_config(args: tuple) -> dict:
    """Train one config and return summary metrics.

    Accepts a single tuple for compatibility with ``Pool.map``:
    ``(run_id, combo_id, repeat, config, n_games, eval_interval,
      eval_games, final_eval_games, seed, swept_keys)``. *seed* seeds the
    agent's exploration; training and evaluation game seeds are fixed ranges.
    """
    run_id, combo_id, repeat, config, n_games, eval_interval, eval_games, final_eval_games, seed, swept_keys = args

    data = GameDataLoader()
    t0 = time.perf_counter()

    if _progress_queue is not None:
        _progress_queue.put(("start", run_id, 0, n_games))

    agent, eval_log = train_for_sweep(
        n_games=n_games,
        data=data,
        config=config,
        eval_interval=eval_interval,
        eval_games=eval_games,
        progress_queue=_progress_queue,
        run_id=run_id,
        seed=seed,
    )

    # Repeat r of every setting plays the same block of evaluation games, and
    # different repeats play different blocks, so pooled repeats are distinct games.
    first_game = repeat * final_eval_games
    vs_greedy = evaluate(agent, final_eval_games, data, opponent="greedy", first_game=first_game)
    vs_random = evaluate(agent, final_eval_games, data, opponent="random", first_game=first_game)
    health = value_health(agent, data)
    elapsed = time.perf_counter() - t0

    return {
        "run_id": run_id,
        "combo_id": combo_id,
        "repeat": repeat,
        "eval_games": final_eval_games,
        "win_rate_greedy": vs_greedy["win_rate"],
        "win_rate_greedy_low": vs_greedy["win_rate_low"],
        "win_rate_greedy_high": vs_greedy["win_rate_high"],
        "pp_delta_greedy": vs_greedy["mean_pp_delta"],
        "win_rate_random": vs_random["win_rate"],
        "pp_delta_random": vs_random["mean_pp_delta"],
        "mean_pp": vs_greedy["mean_pp"],
        "health": health["status"],
        "value_abs": round(health["value_abs"], 2),
        "final_epsilon": round(agent._epsilon, 4),
        "elapsed_seconds": round(elapsed, 1),
        "eval_log": eval_log,
        **{k: config[k] for k in swept_keys if k in config},
    }


# ---------------------------------------------------------------------------
# Progress reader thread
# ---------------------------------------------------------------------------

def _progress_reader(
    queue: multiprocessing.Queue,
    progress: Progress,
    overall_task_id,
    n_games_per_run: int,
) -> None:
    """Background thread that reads worker progress messages and updates bars.

    Messages are tuples: ``(kind, run_id, game_num, n_games)`` where *kind*
    is ``"start"``, ``"progress"``, or ``"done"``.
    """
    run_tasks: dict[int, object] = {}  # run_id -> rich task id

    while True:
        msg = queue.get()
        if msg is _POISON:
            break

        kind, run_id, game_num, n_games = msg

        if kind == "start":
            task_id = progress.add_task(
                f"  run {run_id:>3d}",
                total=n_games,
                completed=0,
            )
            run_tasks[run_id] = task_id

        elif kind == "progress":
            task_id = run_tasks.get(run_id)
            if task_id is not None:
                progress.update(task_id, completed=game_num)

        elif kind == "done":
            task_id = run_tasks.pop(run_id, None)
            if task_id is not None:
                progress.update(task_id, completed=n_games, visible=False)
            progress.advance(overall_task_id)


# ---------------------------------------------------------------------------
# Sweep runner
# ---------------------------------------------------------------------------

def run_sweep(
    sweep_config_path: Path,
    seed: int | None = None,
    out_dir: Path = Path("output"),
) -> list[dict]:
    """Run a full hyperparameter sweep and write its three CSVs to *out_dir*.

    Returns per-run results, ranked by ``sweep_stats.rank_runs``.
    """
    sweep_cfg = json.loads(Path(sweep_config_path).read_text())
    base_config = json.loads(Path(sweep_cfg["base_config"]).read_text())

    n_games = int(sweep_cfg.get("screening_games", 2000))
    eval_interval = int(sweep_cfg.get("screening_eval_interval", 500))
    eval_games = int(sweep_cfg.get("screening_eval_games", 50))
    final_eval_games = int(sweep_cfg.get("final_eval_games", 100))
    max_workers = sweep_cfg.get("max_workers") or default_workers()
    repeats = int(sweep_cfg.get("repeats", 1))

    grid_combos = expand_grid(sweep_cfg["grid"])
    total_runs = len(grid_combos) * repeats
    console.print(
        f"[bold]Sweep:[/bold] {len(grid_combos)} configs x {repeats} repeat(s) "
        f"= {total_runs} runs x {n_games} games, {max_workers} workers"
    )

    swept_keys = list(sweep_cfg["grid"].keys())
    work_items: list[tuple] = []
    run_id = 0
    for combo_id, combo in enumerate(grid_combos):
        config = {**base_config, **combo, "eval_interval": eval_interval}
        for repeat in range(repeats):
            run_seed = (seed + run_id) if seed is not None else None
            work_items.append(
                (run_id, combo_id, repeat, config, n_games, eval_interval,
                 eval_games, final_eval_games, run_seed, swept_keys)
            )
            run_id += 1

    # Spawned workers import numpy after the thread limit is set; forked ones
    # would keep the BLAS thread count the parent already initialised.
    _limit_blas_threads()
    context = multiprocessing.get_context("spawn")
    progress_queue = context.Queue()
    progress_bar = Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        TextColumn("eta"),
        TimeRemainingColumn(),
    )

    results: list[dict] = []
    with progress_bar:
        overall_task = progress_bar.add_task("Sweep: completed runs", total=total_runs)
        reader = threading.Thread(
            target=_progress_reader,
            args=(progress_queue, progress_bar, overall_task, n_games),
            daemon=True,
        )
        reader.start()
        with context.Pool(
            processes=max_workers,
            initializer=_pool_init,
            initargs=(progress_queue,),
        ) as pool:
            for result in pool.imap_unordered(_run_single_config, work_items):
                results.append(result)
        progress_queue.put(_POISON)
        reader.join(timeout=5)

    rank_runs(results)
    summary = aggregate_results(results, swept_keys)
    importance = permutation_importance(results, swept_keys, seed=seed or 0)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "sweep_results.csv", results, _RUN_FIELDS + swept_keys)
    _write_csv(out_dir / "sweep_summary.csv", summary, _SUMMARY_FIELDS + swept_keys)
    _write_csv(out_dir / "sweep_importance.csv", importance, _IMPORTANCE_FIELDS)
    console.print(f"\nResults written to [cyan]{out_dir}[/cyan] (sweep_results, sweep_summary, sweep_importance)")

    _print_summary(summary, swept_keys, n_settings=len(grid_combos))
    _print_importance(importance)
    return results


def _limit_blas_threads() -> None:
    """Set one BLAS thread for the workers this process is about to spawn."""
    for var in _BLAS_THREAD_VARS:
        os.environ[var] = "1"


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

_RUN_FIELDS: list[str] = [
    "rank", "run_id", "combo_id", "repeat", "health", "value_abs",
    "win_rate_greedy", "win_rate_greedy_low", "win_rate_greedy_high", "pp_delta_greedy",
    "win_rate_random", "pp_delta_random", "mean_pp", "eval_games",
    "final_epsilon", "elapsed_seconds",
]
_SUMMARY_FIELDS: list[str] = [
    "rank", "combo_id", "repeats", "unhealthy_runs",
    "median_win_rate", "mean_win_rate", "min_win_rate", "max_win_rate",
    "pooled_low", "pooled_high", "best_of_n_adjusted",
    "median_pp_delta", "median_win_rate_random",
]
_IMPORTANCE_FIELDS: list[str] = ["parameter", "between_ss", "p_value", "mean_by_value"]


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _print_summary(summary: list[dict], swept_keys: list[str], n_settings: int, n: int = 10) -> None:
    """Rich table of the top *n* settings, ranked on win rate against greedy."""
    table = Table(title=f"Top {min(n, len(summary))} of {n_settings} settings vs greedy (equal share 0.25)")
    table.add_column("Rank", style="bold", justify="right")
    table.add_column("Median WR", justify="right", style="green")
    table.add_column("Pooled 95%", justify="right")
    table.add_column("Best-of-N adj.", justify="right")
    table.add_column("Range", justify="right", style="dim")
    table.add_column("Unhealthy", justify="right")
    table.add_column("WR vs random", justify="right", style="dim")
    for k in swept_keys:
        table.add_column(k, justify="right")
    for r in summary[:n]:
        row = [
            str(r["rank"]),
            f"{r['median_win_rate']:.3f}",
            f"{r['pooled_low']:.3f} to {r['pooled_high']:.3f}",
            f"{r['best_of_n_adjusted']:.3f}",
            f"{r['min_win_rate']:.2f} to {r['max_win_rate']:.2f}",
            f"{r['unhealthy_runs']}/{r['repeats']}",
            f"{r['median_win_rate_random']:.3f}",
        ]
        row += [str(r.get(k, "")) for k in swept_keys]
        table.add_row(*row)
    console.print(table)


def _print_importance(importance: list[dict]) -> None:
    if not importance:
        return
    table = Table(title="Parameter importance (permutation test on win rate vs greedy)")
    table.add_column("Parameter", style="bold")
    table.add_column("p-value", justify="right")
    table.add_column("Mean win rate by value")
    for r in importance:
        table.add_row(r["parameter"], f"{r['p_value']:.3f}", r["mean_by_value"])
    console.print(table)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a parallel hyperparameter sweep for Q-learning training."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/sweep_config.json"),
        help="Path to sweep config JSON (default: config/sweep_config.json)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional global random seed for reproducibility",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output"),
        help="Directory for the sweep CSVs (default: output/)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Print grid info without running any training",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    sweep_cfg = json.loads(Path(args.config).read_text())
    grid_combos = expand_grid(sweep_cfg["grid"])
    max_workers = sweep_cfg.get("max_workers") or default_workers()
    repeats = int(sweep_cfg.get("repeats", 1))
    total_runs = len(grid_combos) * repeats

    console.print("[bold]Hyperparameter Sweep[/bold]")
    console.print(f"  Base config: {sweep_cfg['base_config']}")
    console.print(f"  Grid size:   {len(grid_combos)} combinations")
    console.print(f"  Repeats:     {repeats}")
    console.print(f"  Total runs:  {total_runs}")
    console.print(f"  Workers:     {max_workers}")
    console.print(f"  Games/run:   {sweep_cfg.get('screening_games', 2000)}")
    console.print(f"  Eval every:  {sweep_cfg.get('screening_eval_interval', 500)} games")
    console.print(f"  Eval games:  {sweep_cfg.get('screening_eval_games', 50)} (screening)")
    console.print(f"  Final eval:  {sweep_cfg.get('final_eval_games', 100)} games each vs greedy and random")

    for param, values in sweep_cfg["grid"].items():
        console.print(f"  {param}: {values}")

    if args.dry_run:
        console.print("\n[yellow]Dry run: no training performed.[/yellow]")
        return

    console.print()
    run_sweep(args.config, seed=args.seed, out_dir=args.out)


if __name__ == "__main__":
    main()
