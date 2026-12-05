"""Regenerate learning charts L1 to L4 and hyperparameter signals for a finished run.

Usage (from the project root):

    PYTHONPATH=. python output/m12_check/promote_learning_charts.py CONFIG OUT_DIR

Reads the training log and model directory named in CONFIG and writes
OUT_DIR/plots/chart_L*.png and OUT_DIR/hyperparameter_signals.csv.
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
from src.analysis.signals import last_logged_game, write_hyperparameter_signals

config_path = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
config = json.loads(config_path.read_text())
log_path = Path(config["training_log"])
models_dir = Path(config["model_save_dir"])
plots = out_dir / "plots"
plots.mkdir(parents=True, exist_ok=True)

plot_epsilon_decay(log_path, config, plots / "chart_L1_epsilon_decay.png")
plot_win_rate_vs_training(log_path, plots / "chart_L2_win_rate_vs_training.png")
plot_mean_score_training(log_path, plots / "chart_L3_mean_score_training.png")
plot_q_weight_norms(models_dir, plots / "chart_L4_q_weight_norms.png", max_game=last_logged_game(log_path))
write_hyperparameter_signals(log_path, models_dir, config_path, out_dir / "hyperparameter_signals.csv")
print("done")
