"""Hyperparameter signals from a training run.

write_hyperparameter_signals: writes output/hyperparameter_signals.csv with
12 signals computed from the training log, the model checkpoints and a
health check of the final value function.

See requirements sections 13.2 (signals) and 14.6.2 (value health).
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

import numpy as np

from src.ai.q_agent import LegacyModelError, QAgent
from src.ai.value_health import HEALTH_OK, value_health
from src.game.data_loader import GameDataLoader

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hyperparameter signals CSV (requirement 13.2.1)
# ---------------------------------------------------------------------------

_NETWORK_KEYS: tuple[str, ...] = ("W1", "b1", "W2", "b2", "W3", "b3")


def checkpoint_weight_norm(path: Path) -> float | None:
    """L2 norm of every learned parameter in a QAgent checkpoint.

    Linear checkpoints store ``weights`` and ``bias``; network checkpoints
    store ``W1`` to ``b3``; ``w`` is accepted for older files. Returns None
    when the file holds none of these.
    """
    data = np.load(path, allow_pickle=False)
    keys = [k for k in ("weights", "bias", "w", *_NETWORK_KEYS) if k in data.files]
    if not keys:
        return None
    flat = np.concatenate([np.ravel(data[k]).astype(np.float64) for k in keys])
    return float(np.linalg.norm(flat))


def checkpoint_norms(models_dir: Path, max_game: int | None = None) -> list[tuple[int, float]]:
    """``(game, weight norm)`` for each ``checkpoint_<game>.npz`` in *models_dir*, by game.

    A run overwrites the checkpoints up to its own length, so files from an
    earlier, longer run in the same directory have higher game numbers.
    *max_game*, the last game in the current run's training log, leaves
    those out.
    """
    norms: list[tuple[int, float]] = []
    for f in Path(models_dir).glob("checkpoint_*.npz"):
        try:
            game_num = int(f.stem.split("_", 1)[1])
        except (IndexError, ValueError):
            continue
        if max_game is not None and game_num > max_game:
            continue
        norm = checkpoint_weight_norm(f)
        if norm is not None:
            norms.append((game_num, norm))
    return sorted(norms)


def last_logged_game(log_path: Path) -> int | None:
    """The ``game`` of the last entry in a training log, or None if it has none."""
    entries = read_training_log(log_path) if Path(log_path).exists() else []
    return int(entries[-1]["game"]) if entries else None


def read_training_log(log_path: Path) -> list[dict]:
    """Read a newline-delimited JSON training log."""
    entries: list[dict] = []
    with open(log_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def write_hyperparameter_signals(
    log_path: Path,
    models_dir: Path,
    config_path: Path,
    out_path: Path,
) -> None:
    """Compute 12 training signals and write to CSV.

    Schema: signal, value, unit, threshold, status, recommendation
    """
    with open(config_path, encoding="utf-8") as fh:
        config = json.load(fh)

    entries = read_training_log(log_path)
    if not entries:
        logger.warning("hyperparameter_signals skipped: empty training log")
        return

    epsilon_end = config.get("epsilon_end", 0.05)
    last = entries[-1]

    # --- Compute checkpoint weight norms (this run's checkpoints only) ---
    ckpt_norms = checkpoint_norms(models_dir, max_game=int(last["game"]))

    # --- Signal computations ---
    signals: list[dict] = []

    # 1. epsilon_final
    eps_final = last["epsilon"]
    signals.append({
        "signal": "epsilon_final",
        "value": f"{eps_final:.4f}",
        "unit": "",
        "threshold": f"<= {epsilon_end}",
        "status": "OK" if eps_final <= epsilon_end else "WARN",
        "recommendation": "Epsilon has reached floor."
        if eps_final <= epsilon_end else "Train more games to reach epsilon floor.",
    })

    # 2. epsilon_floor
    eps_floor = min(e["epsilon"] for e in entries)
    signals.append({
        "signal": "epsilon_floor",
        "value": f"{eps_floor:.4f}",
        "unit": "",
        "threshold": f"<= {epsilon_end}",
        "status": "OK" if eps_floor <= epsilon_end else "WARN",
        "recommendation": "Floor reached." if eps_floor <= epsilon_end
        else "Epsilon never reached configured floor.",
    })

    # 3. games_to_epsilon_floor
    games_to_floor = "n/a"
    for e in entries:
        if e["epsilon"] <= epsilon_end:
            games_to_floor = str(e["game"])
            break
    signals.append({
        "signal": "games_to_epsilon_floor",
        "value": games_to_floor,
        "unit": "games",
        "threshold": "",
        "status": "OK" if games_to_floor != "n/a" else "WARN",
        "recommendation": f"Floor reached at game {games_to_floor}."
        if games_to_floor != "n/a" else "Floor not yet reached.",
    })

    # 4. win_rate_final
    wr_final = last["win_rate"]
    wr_status = "OK" if wr_final > 0.3 else ("WARN" if wr_final > 0.25 else "CRIT")
    signals.append({
        "signal": "win_rate_final",
        "value": f"{wr_final:.4f}",
        "unit": "",
        "threshold": "> 0.30 OK; > 0.25 WARN; else CRIT",
        "status": wr_status,
        "recommendation": "Agent is winning above baseline."
        if wr_status == "OK" else "Agent is near or below random baseline.",
    })

    # 5. win_rate_peak
    wr_peak = max(e["win_rate"] for e in entries)
    signals.append({
        "signal": "win_rate_peak",
        "value": f"{wr_peak:.4f}",
        "unit": "",
        "threshold": "> 0.30",
        "status": "OK" if wr_peak > 0.3 else "WARN",
        "recommendation": "Peak win rate exceeds baseline."
        if wr_peak > 0.3 else "Peak win rate is low; revise hyperparameters.",
    })

    # 6. win_rate_plateau_game — no improvement for >= 1000 games
    plateau_game = "n/a"
    best_so_far = entries[0]["win_rate"]
    last_improvement_game = entries[0]["game"]
    for e in entries[1:]:
        if e["win_rate"] > best_so_far:
            best_so_far = e["win_rate"]
            last_improvement_game = e["game"]
        elif e["game"] - last_improvement_game >= 1000:
            plateau_game = str(last_improvement_game)
            break
    signals.append({
        "signal": "win_rate_plateau_game",
        "value": plateau_game,
        "unit": "games",
        "threshold": "",
        "status": "OK" if plateau_game != "n/a" else "WARN",
        "recommendation": f"Win rate plateaued at game {plateau_game}."
        if plateau_game != "n/a" else "No plateau detected; agent may still be improving.",
    })

    # 7. score_mean_final
    signals.append({
        "signal": "score_mean_final",
        "value": f"{last['mean_score']:.2f}",
        "unit": "pts",
        "threshold": "",
        "status": "OK",
        "recommendation": f"Final mean score is {last['mean_score']:.1f}.",
    })

    # 8. score_std_final
    std_final = last["std_score"]
    signals.append({
        "signal": "score_std_final",
        "value": f"{std_final:.2f}",
        "unit": "pts",
        "threshold": "",
        "status": "OK" if std_final < 5.0 else "WARN",
        "recommendation": "Score variance is reasonable."
        if std_final < 5.0 else "High score variance; policy may not have converged.",
    })

    # 9. score_std_trend — compare late vs early std
    half = len(entries) // 2
    if half > 0:
        early_std = np.mean([e["std_score"] for e in entries[:half]])
        late_std = np.mean([e["std_score"] for e in entries[half:]])
        trend = "decreasing" if late_std < early_std else "increasing"
        trend_symbol = "\u2193" if late_std < early_std else "\u2191"
    else:
        trend = "n/a"
        trend_symbol = "n/a"
    signals.append({
        "signal": "score_std_trend",
        "value": trend_symbol,
        "unit": "",
        "threshold": "decreasing = OK",
        "status": "OK" if trend == "decreasing" else "WARN",
        "recommendation": "Score variance is narrowing (policy converging)."
        if trend == "decreasing" else "Score variance is widening or flat.",
    })

    # 10. weight_norm_final
    if ckpt_norms:
        wn_final = ckpt_norms[-1][1]
        signals.append({
            "signal": "weight_norm_final",
            "value": f"{wn_final:.4f}",
            "unit": "",
            "threshold": "",
            "status": "OK",
            "recommendation": f"Final weight norm is {wn_final:.2f}.",
        })
    else:
        signals.append({
            "signal": "weight_norm_final",
            "value": "n/a",
            "unit": "",
            "threshold": "",
            "status": "WARN",
            "recommendation": "No checkpoints found.",
        })

    # 11. weight_norm_delta
    if len(ckpt_norms) >= 2:
        wn_delta = ckpt_norms[-1][1] - ckpt_norms[0][1]
        delta_pct = abs(wn_delta) / (ckpt_norms[0][1] or 1) * 100
        signals.append({
            "signal": "weight_norm_delta",
            "value": f"{wn_delta:+.4f}",
            "unit": "",
            "threshold": "< 10% change = stable",
            "status": "OK" if delta_pct < 10 else "WARN",
            "recommendation": "Weights are stable."
            if delta_pct < 10 else "Weights are still shifting; consider more training.",
        })
    else:
        signals.append({
            "signal": "weight_norm_delta",
            "value": "n/a",
            "unit": "",
            "threshold": "",
            "status": "WARN",
            "recommendation": "Need at least 2 checkpoints to compute delta.",
        })

    # 12. value_health (requirement 14.6.2)
    latest = models_dir / f"checkpoint_{ckpt_norms[-1][0]}.npz" if ckpt_norms else None
    signals.append(_value_health_signal(models_dir, latest))

    # --- Write CSV ---
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["signal", "value", "unit", "threshold", "status", "recommendation"]
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(signals)

    logger.info("Wrote %d hyperparameter signals to %s", len(signals), out_path)


_HEALTH_ADVICE: dict[str, str] = {
    "ok": "Value function distinguishes moves and stays in a plausible range.",
    "dead": "Value function gives every move the same value, so the agent plays as greedy "
            "with arbitrary ties. A falling TD error here is not convergence.",
    "diverged": "Value function has diverged (non-finite or far beyond any reachable score). "
                "Lower alpha, set max_step_norm, or use value_target monte_carlo.",
}


def _value_health_signal(models_dir: Path, latest_checkpoint: Path | None) -> dict:
    """Health of the final model, or of the run's latest checkpoint if there is no final model."""
    final = models_dir / "trained_agent.npz"
    path = final if final.exists() else latest_checkpoint
    row = {"signal": "value_health", "unit": "", "threshold": "ok"}
    if path is None:
        return {**row, "value": "n/a", "status": "WARN", "recommendation": "No model found."}
    try:
        data = GameDataLoader()
        agent = QAgent.load(path, data)
    except LegacyModelError:
        return {**row, "value": "n/a", "status": "WARN",
                "recommendation": f"{path.name} predates the afterstate encoding."}
    health = value_health(agent, data)
    return {
        **row,
        "value": health["status"],
        "status": "OK" if health["status"] == HEALTH_OK else "WARN",
        "recommendation": f"{_HEALTH_ADVICE[health['status']]} Mean |V| {health['value_abs']:.1f}.",
    }
