"""Chart L2 from an early learning curve (``tools/early_curve.py``).

Plots the win rate against random and against greedy opponents at game 0
and every few games after, each with its Wilson 95% band, over the y range
0.2 to 1.0 where the learning happens. Marks the first point whose greedy
interval lies wholly above the 0.25 equal share. With the run's
``final_eval.json`` it also states the full run's final result.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


_RANDOM = "#2196F3"
_GREEDY = "#E67E22"
_SERIES = (("", "vs 3 random", _RANDOM), ("_greedy", "vs 3 greedy", _GREEDY))
Y_RANGE: tuple[float, float] = (0.2, 1.0)


def read_curve(path: Path) -> list[dict]:
    """Entries of an ``early_curve.jsonl`` file, in game order."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return sorted((json.loads(line) for line in lines if line.strip()), key=lambda e: e["game"])


def first_game_above_equal(entries: list[dict], suffix: str = "_greedy") -> int | None:
    """First game whose Wilson interval lies wholly above 0.25, or None."""
    for e in entries:
        if e[f"win_rate_low{suffix}"] > 0.25:
            return int(e["game"])
    return None


def final_note(final_eval: Path) -> str:
    """One line with a run's final evaluation against greedy and random."""
    record = json.loads(Path(final_eval).read_text(encoding="utf-8"))
    rates = {r["opponent"]: r for r in record["results"]}
    greedy, rand = rates["greedy"], rates["random"]
    return (f"After {record['games']} games: {greedy['win_rate']:.3f} vs greedy "
            f"({greedy['win_rate_low']:.3f} to {greedy['win_rate_high']:.3f}), "
            f"{rand['win_rate']:.3f} vs random, over {greedy['n_games']} held-out games")


def plot_early_win_rate(curve_path: Path, out_path: Path, final_eval: Path | None = None) -> None:
    """Write chart L2 from *curve_path*; *final_eval* adds the run's final evaluation."""
    entries = read_curve(curve_path)
    games = [e["game"] for e in entries]
    n_eval = entries[0]["eval_games"]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for suffix, label, color in _SERIES:
        ax.fill_between(games, [e[f"win_rate_low{suffix}"] for e in entries],
                        [e[f"win_rate_high{suffix}"] for e in entries], color=color, alpha=0.15, linewidth=0)
        ax.plot(games, [e[f"win_rate{suffix}"] for e in entries], "o-", color=color,
                linewidth=2, markersize=4, label=label)
    ax.axhline(0.25, color="grey", linestyle="--", linewidth=1, label="equal share (0.25)")

    start = entries[0]
    ax.annotate("untrained: plays as greedy",
                xy=(0, start["win_rate_greedy"]), xytext=(games[-1] * 0.08, 0.30),
                arrowprops={"arrowstyle": "->", "color": "grey"}, fontsize=8)
    beats = first_game_above_equal(entries)
    if beats is not None:
        e = next(e for e in entries if e["game"] == beats)
        ax.annotate(f"beats greedy from game {beats}",
                    xy=(beats, e["win_rate_greedy"]), xytext=(beats + games[-1] * 0.15, e["win_rate_greedy"] - 0.04),
                    arrowprops={"arrowstyle": "->", "color": "grey"}, fontsize=8)
    if final_eval is not None:
        ax.text(0.99, 0.012, final_note(final_eval),
                transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color="#444444")

    ax.set_xlim(0, games[-1])
    ax.set_ylim(*Y_RANGE)
    ax.set_xlabel("Training games")
    ax.set_ylabel("Win rate")
    ax.set_title(f"L2: Win rate over the first {games[-1]} training games "
                 f"({n_eval} held-out games per point, Wilson 95%)", fontsize=10)
    ax.grid(axis="y", color="#DDDDDD", linewidth=0.5)
    ax.legend(loc="center right", fontsize=8)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight", dpi=100)
    plt.close(fig)
