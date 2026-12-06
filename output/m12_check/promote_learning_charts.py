"""Regenerate learning charts L1 to L4 and hyperparameter signals for a finished run.

Usage (from the project root):

    PYTHONPATH=. python output/m12_check/promote_learning_charts.py CONFIG OUT_DIR [EARLY_CURVE]

Reads the training log and model directory named in CONFIG and writes
OUT_DIR/plots/chart_L*.png and OUT_DIR/hyperparameter_signals.csv. With
EARLY_CURVE (an ``early_curve.jsonl`` from ``tools/early_curve.py``), chart
L2 shows the run's first games from that file, with the run's
final_eval.json (next to the training log) as a note; without it, L2 shows
the training log's evaluations.
"""

import json
import sys
from pathlib import Path

from src.analysis.plots import (
    plot_epsilon_decay,
    plot_mean_score_training,
    plot_q_weight_norms,
    plot_win_rate_vs_training,
)
from src.analysis.early_curve_plot import plot_early_win_rate
from src.analysis.signals import last_logged_game, write_hyperparameter_signals

config_path = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
early_curve = Path(sys.argv[3]) if len(sys.argv) > 3 else None
config = json.loads(config_path.read_text())
log_path = Path(config["training_log"])
models_dir = Path(config["model_save_dir"])
plots = out_dir / "plots"
plots.mkdir(parents=True, exist_ok=True)

plot_epsilon_decay(log_path, config, plots / "chart_L1_epsilon_decay.png")
if early_curve is not None:
    final_eval = log_path.parent / "final_eval.json"
    plot_early_win_rate(early_curve, plots / "chart_L2_win_rate_vs_training.png",
                        final_eval=final_eval if final_eval.exists() else None)
else:
    plot_win_rate_vs_training(log_path, plots / "chart_L2_win_rate_vs_training.png")
plot_mean_score_training(log_path, plots / "chart_L3_mean_score_training.png")
plot_q_weight_norms(models_dir, plots / "chart_L4_q_weight_norms.png", max_game=last_logged_game(log_path))
write_hyperparameter_signals(log_path, models_dir, config_path, out_dir / "hyperparameter_signals.csv")
print("done")
