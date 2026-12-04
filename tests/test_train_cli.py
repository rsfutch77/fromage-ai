"""Tests for helpers in src/train.py. Requirement 14.7.3."""

from __future__ import annotations

from types import SimpleNamespace

from src.ai.evaluation import seat_win_rates
from src.train import _seat_line


def test_seat_rates_split_shared_wins():
    results = [SimpleNamespace(winner_ids=[0]), SimpleNamespace(winner_ids=[0, 3])]
    assert seat_win_rates(results) == [0.75, 0.0, 0.0, 0.25]


def test_seat_line_formats_each_seat_with_interval():
    line = _seat_line("Greedy x4", [0.25, 0.25, 0.25, 0.25], 100)
    assert line.startswith("Seat advantage, Greedy x4: seat 0 0.250 (0.")
    assert line.count("seat ") == 4
