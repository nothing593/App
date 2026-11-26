"""Tests for summary metrics."""

from __future__ import annotations

import numpy as np
import pytest

from app.engine.metrics import (
    corpus_stats,
    depletion_probability,
    goal_month,
    goal_success_probability,
    real_value,
    year_end_balances,
)
from app.engine.simulate import SimulationParams, SimulationResult, WithdrawalPlan, simulate


@pytest.fixture(scope="module")
def result_no_withdrawal() -> SimulationResult:
    return simulate(
        SimulationParams(
            monthly_sip=10_000,
            years_accumulate=10,
            expected_annual_return=0.12,
            annual_volatility=0.18,
            n_paths=2_000,
        )
    )


def test_goal_success_is_one_when_goal_zero(result_no_withdrawal: SimulationResult) -> None:
    at_goal = result_no_withdrawal.balances[:, goal_month(result_no_withdrawal) - 1]
    assert goal_success_probability(at_goal, 0.0) == 1.0


def test_goal_success_is_zero_when_goal_astronomical(
    result_no_withdrawal: SimulationResult,
) -> None:
    at_goal = result_no_withdrawal.balances[:, goal_month(result_no_withdrawal) - 1]
    assert goal_success_probability(at_goal, 1e30) == 0.0


def test_goal_success_in_between(result_no_withdrawal: SimulationResult) -> None:
    at_goal = result_no_withdrawal.balances[:, -1]
    median = float(np.median(at_goal))
    assert goal_success_probability(at_goal, median) == pytest.approx(0.5, abs=0.01)


def test_depletion_zero_without_withdrawal_phase(result_no_withdrawal: SimulationResult) -> None:
    assert depletion_probability(None) == 0.0
    assert depletion_probability(result_no_withdrawal.depleted) == 0.0


def test_depletion_probability_with_aggressive_withdrawals() -> None:
    res = simulate(
        SimulationParams(
            monthly_sip=1_000,
            years_accumulate=1,
            expected_annual_return=0.1,
            annual_volatility=0.2,
            n_paths=500,
            withdrawal=WithdrawalPlan(years=5, monthly_withdrawal_today=50_000),
        )
    )
    assert depletion_probability(res.depleted) == 1.0


def test_goal_month_is_end_of_accumulation_with_withdrawals() -> None:
    res = simulate(
        SimulationParams(
            monthly_sip=1_000,
            years_accumulate=3,
            expected_annual_return=0.1,
            annual_volatility=0.2,
            n_paths=10,
            withdrawal=WithdrawalPlan(years=2, monthly_withdrawal_today=100),
        )
    )
    assert goal_month(res) == 36


def test_year_end_balances_shape_and_values() -> None:
    balances = np.arange(2 * 24, dtype=float).reshape(2, 24)
    ye = year_end_balances(balances)
    assert ye.shape == (2, 3)
    np.testing.assert_array_equal(ye[0], [0.0, 11.0, 23.0])


def test_corpus_stats() -> None:
    stats = corpus_stats(np.arange(1, 101, dtype=float))
    assert stats.median == pytest.approx(50.5)
    assert stats.mean == pytest.approx(50.5)
    assert stats.p5 < stats.median < stats.p95


def test_real_value_deflates() -> None:
    assert real_value(106.0, 12, 0.06) == pytest.approx(100.0)
    assert real_value(100.0, 0, 0.06) == pytest.approx(100.0)
