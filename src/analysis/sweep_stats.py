"""Statistics for ranking hyperparameter sweep results. Requirement 14.5.

Every run row from ``src.sweep`` carries ``win_rate_greedy`` (final
evaluation against three greedy opponents), ``pp_delta_greedy``,
``eval_games`` and ``health`` (``src.ai.value_health``).

- ``rank_runs``: runs whose value function is not ``ok`` rank last, the rest
  by win rate against greedy.
- ``aggregate_results``: one row per setting, ranked by the median of its
  repeats. A setting with any unhealthy repeat ranks after every healthy one.
  Each row carries a Wilson interval over the pooled evaluation games (each
  repeat is evaluated on its own block of held-out games, so the pool holds
  distinct games, and the interval describes those game setups) and a
  best-of-N figure: the median minus ``sqrt(2 ln N)`` standard errors, the
  expected excess of the best of N settings that are in truth equal.
- ``permutation_importance``: for each swept parameter, how much of the
  spread in win rate its values explain, with a permutation p-value.
"""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict

from src.ai.evaluation import wilson_interval
from src.ai.value_health import HEALTH_OK

METRIC: str = "win_rate_greedy"
TIEBREAK: str = "pp_delta_greedy"


def rank_runs(results: list[dict]) -> list[dict]:
    """Sort per-run rows in place (unhealthy last, then best metric first) and number them."""
    results.sort(key=lambda r: (r["health"] != HEALTH_OK, -r[METRIC], -r[TIEBREAK]))
    for rank, r in enumerate(results, 1):
        r["rank"] = rank
    return results


def aggregate_results(results: list[dict], swept_keys: list[str]) -> list[dict]:
    """One row per setting (``combo_id``), ranked as the module docstring says."""
    by_combo: dict[int, list[dict]] = defaultdict(list)
    for r in results:
        by_combo[r["combo_id"]].append(r)
    discount = _best_of_n_factor(len(by_combo))

    rows: list[dict] = []
    for combo_id, runs in by_combo.items():
        rates = [r[METRIC] for r in runs]
        n_games = sum(r["eval_games"] for r in runs)
        wins = sum(r[METRIC] * r["eval_games"] for r in runs)
        low, high = wilson_interval(wins, n_games)
        median = statistics.median(rates)
        se = _standard_error(rates, wins / n_games if n_games else 0.0, n_games)
        row = {
            "combo_id": combo_id,
            "repeats": len(runs),
            "unhealthy_runs": sum(r["health"] != HEALTH_OK for r in runs),
            "median_win_rate": round(median, 4),
            "mean_win_rate": round(statistics.fmean(rates), 4),
            "min_win_rate": round(min(rates), 4),
            "max_win_rate": round(max(rates), 4),
            "pooled_low": round(low, 4),
            "pooled_high": round(high, 4),
            "best_of_n_adjusted": round(median - discount * se, 4),
            "median_pp_delta": round(statistics.median(r[TIEBREAK] for r in runs), 2),
            "median_win_rate_random": round(statistics.median(r["win_rate_random"] for r in runs), 4),
        }
        for k in swept_keys:
            row[k] = runs[0].get(k)
        rows.append(row)

    rows.sort(key=lambda r: (r["unhealthy_runs"] > 0, -r["median_win_rate"], -r["median_pp_delta"]))
    for rank, r in enumerate(rows, 1):
        r["rank"] = rank
    return rows


def permutation_importance(
    results: list[dict],
    swept_keys: list[str],
    n_permutations: int = 2000,
    seed: int = 0,
) -> list[dict]:
    """Per swept parameter with more than one value: spread explained and its p-value.

    The statistic is the between-group sum of squares of the run-level win
    rate against greedy, grouped by the parameter's value. The p-value is the
    share of label permutations reaching the observed statistic, counting the
    observed labelling itself. Rows are sorted by p-value.
    """
    rng = random.Random(seed)
    metric = [r[METRIC] for r in results]
    rows: list[dict] = []
    for key in swept_keys:
        labels = [_label(r.get(key)) for r in results]
        if len(set(labels)) < 2:
            continue
        observed = _between_ss(metric, labels)
        shuffled = list(labels)
        reached = 0
        for _ in range(n_permutations):
            rng.shuffle(shuffled)
            if _between_ss(metric, shuffled) >= observed - 1e-12:
                reached += 1
        means = _group_means(metric, labels)
        rows.append({
            "parameter": key,
            "between_ss": round(observed, 6),
            "p_value": round((reached + 1) / (n_permutations + 1), 4),
            "mean_by_value": "; ".join(f"{v}={m:.3f}" for v, m in means.items()),
        })
    rows.sort(key=lambda r: r["p_value"])
    return rows


def _best_of_n_factor(n: int) -> float:
    """``sqrt(2 ln N)``: roughly how many standard errors the best of N equal settings overstates by."""
    return math.sqrt(2.0 * math.log(n)) if n > 1 else 0.0


def _standard_error(rates: list[float], pooled: float, n_games: int) -> float:
    """The larger of the binomial error over pooled games and the error across repeats."""
    binomial = math.sqrt(pooled * (1.0 - pooled) / n_games) if n_games else 0.0
    across = statistics.stdev(rates) / math.sqrt(len(rates)) if len(rates) > 1 else 0.0
    return max(binomial, across)


def _label(value: object) -> str:
    return str(value)


def _group_means(metric: list[float], labels: list[str]) -> dict[str, float]:
    groups: dict[str, list[float]] = defaultdict(list)
    for m, lab in zip(metric, labels):
        groups[lab].append(m)
    return {lab: statistics.fmean(vals) for lab, vals in sorted(groups.items())}


def _between_ss(metric: list[float], labels: list[str]) -> float:
    grand = statistics.fmean(metric)
    groups: dict[str, list[float]] = defaultdict(list)
    for m, lab in zip(metric, labels):
        groups[lab].append(m)
    return sum(len(v) * (statistics.fmean(v) - grand) ** 2 for v in groups.values())
