"""Re-run the final evaluation of every collected seed with tie-breaks reseeded per game.

Usage (from the project root):

    PYTHONPATH=. python output/random_setup/reevaluate_seeds.py SEEDS_DIR [SEEDS_DIR ...]

Loads SEEDS_DIR/sN/_out/models/trained_agent.npz for every seed and writes
SEEDS_DIR/sN/_out/final_eval_reseeded.json in the format of final_eval.json:
500 held-out games against three random and three greedy agents, seats
rotated. Since requirement 14.3.8 the result depends only on the model, so
these files replace the evaluations the runs wrote straight after training.
Runs up to 19 models at once, one BLAS thread each.
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import json  # noqa: E402
import sys  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

EVAL_GAMES = 500
WORKERS = 19


def reevaluate(out_dir: Path) -> str:
    from src.ai.evaluation import OPPONENTS, evaluate
    from src.ai.q_agent import QAgent
    from src.game.data_loader import GameDataLoader

    data = GameDataLoader()
    model = out_dir / "models" / "trained_agent.npz"
    agent = QAgent.load(model, data)
    original = json.loads((out_dir / "final_eval.json").read_text(encoding="utf-8"))
    results = [evaluate(agent, EVAL_GAMES, data, opponent=o) for o in OPPONENTS]
    record = dict(original, model=str(model), eval_games=EVAL_GAMES, results=results)
    (out_dir / "final_eval_reseeded.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return str(out_dir)


if __name__ == "__main__":
    dirs = [p.parent for d in sys.argv[1:] for p in sorted(Path(d).glob("s*/_out/final_eval.json"))]
    with ProcessPoolExecutor(max_workers=min(WORKERS, len(dirs))) as pool:
        for done in pool.map(reevaluate, dirs):
            print(done, flush=True)
