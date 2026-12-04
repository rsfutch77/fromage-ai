"""Run one training job on a Crucible worker.

Usage (from the project root, as Crucible runs it in the unpacked payload)::

    python tools/crucible_train.py CONFIG SEED GAMES EVAL_GAMES OUT

Copies CONFIG to OUT/config.json with the model directory and training log
moved under OUT, then runs ``python -m src.train`` with that config and SEED.
OUT ends up with config.json, models/, training_log.jsonl, final_eval.json
and run.log. While training runs, the number of games logged so far is
reported on stdout as ``CRUCIBLE_PROGRESS`` lines, which Crucible turns into
a time left.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

POLL_SECONDS = 30
ROOT = Path(__file__).resolve().parent.parent


def _job_config(config_path: Path, out: Path) -> Path:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["model_save_dir"] = str(out / "models")
    config["training_log"] = str(out / "training_log.jsonl")
    path = out / "config.json"
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def _report_progress(log_path: Path, eval_interval: int, games: int) -> None:
    if log_path.exists():
        lines = sum(1 for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip())
        # Crucible reads this line from stdout; it is not diagnostic output.
        print(f"CRUCIBLE_PROGRESS {min(lines * eval_interval / games, 1.0):.3f}", flush=True)


def main() -> int:
    config_path, seed, games, eval_games, out = sys.argv[1:6]
    out_dir = Path(out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    job_config = _job_config(ROOT / config_path, out_dir)
    eval_interval = int(json.loads(job_config.read_text(encoding="utf-8")).get("eval_interval", 500))

    command = [
        sys.executable, "-m", "src.train",
        "--config", str(job_config), "--seed", seed, "--games", games,
        "--eval-games", eval_games, "--out", str(out_dir),
    ]
    # One BLAS thread: several one-core jobs share a worker.
    env = dict(
        os.environ, PYTHONIOENCODING="utf-8",
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
    )
    with (out_dir / "run.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)
        while process.poll() is None:
            time.sleep(POLL_SECONDS)
            _report_progress(out_dir / "training_log.jsonl", eval_interval, int(games))
    return process.returncode


if __name__ == "__main__":
    sys.exit(main())
