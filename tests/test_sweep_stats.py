"""Tests for src/analysis/sweep_stats.py. Requirements 14.5.1 to 14.5.3."""

from __future__ import annotations

import math

import pytest

from src.analysis.sweep_stats import aggregate_results, permutation_importance, rank_runs


def _run(combo_id: int, rate: float, alpha: float, health: str = "ok", decay: int = 1000) -> dict:
    return {
        "combo_id": combo_id,
        "win_rate_greedy": rate,
        "pp_delta_greedy": rate * 10,
        "win_rate_random": 0.8,
        "eval_games": 100,
        "health": health,
        "alpha": alpha,
        "decay": decay,
    }


def test_rank_runs_puts_unhealthy_last() -> None:
    runs = [_run(0, 0.9, 0.1, health="diverged"), _run(1, 0.2, 0.2), _run(2, 0.4, 0.3, health="dead")]
    ranked = rank_runs(runs)
    assert [r["win_rate_greedy"] for r in ranked] == [0.2, 0.9, 0.4]
    assert [r["rank"] for r in ranked] == [1, 2, 3]


def test_aggregate_ranks_on_median_not_mean() -> None:
    """One lucky repeat lifts a mean but not a median (14.5.1)."""
    lucky = [_run(0, r, 0.1) for r in (0.10, 0.12, 0.90)]   # median 0.12, mean 0.37
    steady = [_run(1, r, 0.2) for r in (0.30, 0.31, 0.32)]  # median 0.31, mean 0.31
    rows = aggregate_results(lucky + steady, ["alpha"])
    assert rows[0]["combo_id"] == 1
    assert rows[0]["median_win_rate"] == pytest.approx(0.31)


def test_aggregate_puts_setting_with_unhealthy_repeat_last() -> None:
    shaky = [_run(0, 0.6, 0.1), _run(0, 0.6, 0.1), _run(0, 0.6, 0.1, health="diverged")]
    plain = [_run(1, 0.3, 0.2)] * 3
    rows = aggregate_results(shaky + plain, ["alpha"])
    assert [r["combo_id"] for r in rows] == [1, 0]
    assert rows[1]["unhealthy_runs"] == 1


def test_aggregate_pooled_interval_and_best_of_n() -> None:
    """Pooled Wilson interval covers the pooled rate; the best-of-N figure sits below the median (14.5.2)."""
    rows = aggregate_results([_run(0, 0.3, 0.1)] * 2 + [_run(1, 0.2, 0.2)] * 2, ["alpha"])
    top = rows[0]
    assert top["pooled_low"] < 0.3 < top["pooled_high"]
    se = math.sqrt(0.3 * 0.7 / 200)
    assert top["best_of_n_adjusted"] == pytest.approx(0.3 - math.sqrt(2 * math.log(2)) * se, abs=1e-4)


def test_single_setting_has_no_discount() -> None:
    rows = aggregate_results([_run(0, 0.3, 0.1)] * 3, ["alpha"])
    assert rows[0]["best_of_n_adjusted"] == pytest.approx(0.3)


def test_permutation_finds_the_parameter_that_matters() -> None:
    """alpha separates the results cleanly; decay is unrelated to them (14.5.3)."""
    runs = []
    for i in range(8):
        runs.append(_run(0, 0.10 + 0.001 * i, alpha=0.1, decay=1000 if i % 2 else 2000))
        runs.append(_run(1, 0.40 + 0.001 * i, alpha=0.5, decay=1000 if i % 2 else 2000))
    rows = {r["parameter"]: r for r in permutation_importance(runs, ["alpha", "decay"], n_permutations=500)}
    assert rows["alpha"]["p_value"] < 0.01
    assert rows["decay"]["p_value"] > 0.2
    assert "0.1=0.1" in rows["alpha"]["mean_by_value"]


def test_permutation_skips_constant_parameters() -> None:
    runs = [_run(0, 0.2, 0.1), _run(0, 0.3, 0.1)]
    assert permutation_importance(runs, ["alpha"]) == []
