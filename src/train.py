"""Entry point: train the Q-learning agent via self-play.

Usage::

    python -m src.train --games 10000 --config config/agent_config.json
    python -m src.train --games 500 --seed 42
    python -m src.train --games 500 --charts --eval-games 200 --db data/results.db --out output/

See requirements section 11.2.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import time
from pathlib import Path
from typing import TYPE_CHECKING

from rich.console import Console
from rich.table import Table

from src.ai.evaluation import (
    EQUAL_SHARE, OPPONENTS, evaluate, mirror_match, wilson_interval,
)
from src.ai.q_agent import QAgent
from src.ai.training import train
from src.game.data_loader import GameDataLoader

if TYPE_CHECKING:
    from src.analysis.results_db import ResultsDB, ResultsView

console = Console()
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")

_SELF_PLAY_LABEL = "QAgent x4 self-play"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train QAgent via self-play Q-learning.")
    parser.add_argument(
        "--games",
        type=int,
        default=6000,
        help="Number of self-play training games (default: 6000)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/agent_config.json"),
        help="Path to agent config JSON (default: config/agent_config.json)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional global random seed for reproducibility",
    )
    parser.add_argument(
        "--charts",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Generate analysis charts after training (default: off). Use --charts to enable.",
    )
    parser.add_argument(
        "--eval-games",
        type=int,
        default=500,
        help="Games per opponent for the final evaluation, and self-play games for --charts (default: 500).",
    )
    parser.add_argument(
        "--db",
        type=str,
        default="data/results.db",
        help="Path to SQLite results DB (used when --charts is set, default: data/results.db)",
    )
    parser.add_argument(
        "--out",
        type=str,
        default="output/",
        help="Output directory for charts (used when --charts is set, default: output/)",
    )
    parser.add_argument(
        "--learning-plots",
        action="store_true",
        default=False,
        help="[Milestone 9] Generate learning-performance charts after training.",
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=None,
        help="Load a saved model (.npz) instead of training. Skips training, goes straight to evaluation and charts.",
    )
    return parser.parse_args()


def _self_play_charts(agent: QAgent, data: GameDataLoader, args: argparse.Namespace) -> None:
    """Strategy charts from games where the trained agent plays all four seats.

    Games use held-out evaluation seeds with seats fixed, so they double as a
    mirror match: the summary reports each seat's win rate for the trained
    agent and, for comparison, for random and greedy play (requirements
    14.7.2 and 14.7.3). The games are stored under a label unique to this
    run and the charts read only that label.
    """
    from src.analysis.results_db import ResultsDB

    label = f"{_SELF_PLAY_LABEL} {args.model.name if args.model else 'trained'} {time.strftime('%Y%m%d-%H%M%S')}"
    n = args.eval_games
    self_play = mirror_match(agent, n, data)
    results = self_play["results"]

    db = ResultsDB(Path(args.db))
    for r in results:
        db.store_result(r, label)
    console.print(f"Stored {len(results)} self-play games in [cyan]{args.db}[/cyan] as '{label}'")

    console.print("Measuring seat advantage for random and greedy play...")
    context = [_seat_line("Trained agent x4", self_play["seat_win_rate"], n)]
    for policy in ("random", "greedy"):
        mirror = mirror_match(policy, n, data)
        context.append(_seat_line(f"{policy.capitalize()} x4", mirror["seat_win_rate"], n))
    context.append(f"An equal seat wins {EQUAL_SHARE:.2f}; intervals are Wilson 95% over {args.eval_games} games.")

    out_dir = Path(args.out)
    console.print(f"Generating charts to [cyan]{out_dir}[/cyan]...")
    _generate_charts(
        db.view(label), out_dir,
        source=f"the trained agent in all four seats, held-out seeds ('{label}')",
        context=context,
    )


def _seat_line(name: str, rates: list[float], n: int) -> str:
    """One context line: each seat's win rate over *n* games and its Wilson interval."""
    parts = []
    for seat, rate in enumerate(rates):
        low, high = wilson_interval(rate * n, n)
        parts.append(f"seat {seat} {rate:.3f} ({low:.2f} to {high:.2f})")
    return f"Seat advantage, {name}: " + ", ".join(parts)


def _generate_charts(
    db: "ResultsDB | ResultsView",
    out_dir: Path,
    source: str | None = None,
    context: list[str] | None = None,
) -> None:
    from src.analysis import plots
    from src.analysis.exports import write_strategy_summary

    plot_fns = [
        plots.plot_structure_frequency,
        plots.plot_points_per_venue,
        plots.plot_win_rate_by_board,
        plots.plot_fruit_usage,
        plots.plot_orders_share,
        plots.plot_unused_resources_share,
        plots.plot_winner_vs_loser_radar,
        plots.plot_board_venue_heatmap,
        plots.plot_cheese_age_distribution,
        plots.plot_structure_unlock_by_outcome,
        plots.plot_headquarters_by_board,
        plots.plot_parlour_usage_vs_win_rate,
        plots.plot_villes_region_control,
        plots.plot_fruit_balance_scatter,
    ]
    plots_dir = out_dir / "plots"
    for fn in plot_fns:
        fn(db, plots_dir)
    write_strategy_summary(db, out_dir / "strategy_summary.md", source=source, context=context)


def _generate_learning_plots(config_path: Path, out_dir: Path) -> None:
    """Generate L1–L4 learning charts and hyperparameter signals CSV."""
    import json as _json

    from src.analysis.signals import last_logged_game, write_hyperparameter_signals
    from src.analysis.plots import (
        plot_epsilon_decay,
        plot_mean_score_training,
        plot_q_weight_norms,
        plot_win_rate_vs_training,
    )

    with open(config_path, encoding="utf-8") as fh:
        config = _json.load(fh)

    # The same paths train() writes to.
    log_path = Path(config.get("training_log", "output/training_log.jsonl"))
    models_dir = Path(config.get("model_save_dir", "models/"))
    plots_dir = out_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    if not log_path.exists():
        console.print(f"[yellow]Training log not found at {log_path}; skipping learning plots.[/yellow]")
        return

    console.print(f"Generating learning charts to [cyan]{plots_dir}[/cyan]…")
    plot_epsilon_decay(log_path, config, plots_dir / "chart_L1_epsilon_decay.png")
    plot_win_rate_vs_training(log_path, plots_dir / "chart_L2_win_rate_vs_training.png")
    plot_mean_score_training(log_path, plots_dir / "chart_L3_mean_score_training.png")
    plot_q_weight_norms(models_dir, plots_dir / "chart_L4_q_weight_norms.png", max_game=last_logged_game(log_path))

    signals_path = out_dir / "hyperparameter_signals.csv"
    write_hyperparameter_signals(log_path, models_dir, config_path, signals_path)
    console.print(f"Wrote hyperparameter signals to [cyan]{signals_path}[/cyan]")


def _write_final_eval(args: argparse.Namespace, results: list[dict]) -> Path:
    """Write the final evaluation to OUT, so runs on other machines can be combined.

    A training run writes ``final_eval.json``, which records its config,
    game count and seed. Evaluating a saved model (``--model``) writes
    ``model_eval.json`` instead, so it never replaces a training record in
    the same directory.
    """
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / ("model_eval.json" if args.model else "final_eval.json")
    record = {
        "model": str(args.model) if args.model else None,
        "config": None if args.model else str(args.config),
        "games": None if args.model else args.games,
        "seed": args.seed,
        "eval_games": args.eval_games,
        "results": results,
    }
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return path


def main() -> None:
    args = _parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    data = GameDataLoader()

    if args.model is not None:
        console.print(f"[bold]Loading model[/bold] from {args.model}")
        agent = QAgent.load(args.model, data)
    else:
        console.print(f"[bold]Training QAgent[/bold] — {args.games} games, config: {args.config}")
        agent = train(n_games=args.games, data=data, config_path=args.config, seed=args.seed)

    console.print(
        f"\n[bold green]{'Model loaded' if args.model else 'Training complete'}.[/bold green] "
        f"Running final evaluation ({args.eval_games} games)…"
    )

    if args.charts:
        _self_play_charts(agent, data, args)

    table = Table(
        title=(
            f"Final Evaluation ({args.eval_games} games per opponent, held-out seeds, seats rotated; "
            f"an equal player wins {EQUAL_SHARE:.2f})"
        )
    )
    table.add_column("Opponents (x3)", style="cyan")
    table.add_column("Win Rate", justify="right", style="magenta")
    table.add_column("Wilson 95%", justify="right")
    table.add_column("Mean PP", justify="right")
    table.add_column("PP Delta", justify="right")
    results = []
    for opponent in OPPONENTS:
        result = evaluate(agent, args.eval_games, data, opponent=opponent)
        results.append(result)
        table.add_row(
            opponent,
            f"{result['win_rate']:.3f}",
            f"{result['win_rate_low']:.3f} to {result['win_rate_high']:.3f}",
            f"{result['mean_pp']:.1f}",
            f"{result['mean_pp_delta']:+.1f}",
        )
    console.print(table)
    _write_final_eval(args, results)

    if args.learning_plots:
        _generate_learning_plots(args.config, Path(args.out))


if __name__ == "__main__":
    main()
