"""Tests for the pure NumPy Monte Carlo engine."""

from __future__ import annotations

import numpy as np
import pytest

from app.config import MONTHS_PER_YEAR, PERCENTILES
from app.engine.metrics import percentile_bands
from app.engine.simulate import (
    SimulationParams,
    WithdrawalPlan,
    monthly_log_params,
    run_paths,
    simulate,
)

REL_TOL = 1e-6


def deterministic_loop(
    sip: float,
    stepup: float,
    years: int,
    r: float,
    inflation: float = 0.06,
    wd_years: int = 0,
    wd_today: float = 0.0,
) -> list[float]:
    """Plain-Python reference implementation of the same schedule with sigma = 0."""
    g = (1.0 + r) ** (1.0 / 12.0)
    balance = 0.0
    out: list[float] = []
    for m in range(years * 12):
        balance = (balance + sip * (1.0 + stepup) ** (m // 12)) * g
        out.append(balance)
    for m in range(years * 12, (years + wd_years) * 12):
        w = wd_today * (1.0 + inflation) ** (m // 12)
        balance = max(balance - w, 0.0) * g
        out.append(balance)
    return out


def test_log_params_zero_vol_match_monthly_compounding() -> None:
    log_mean, log_std = monthly_log_params(0.12, 0.0)
    assert log_std == 0.0
    assert np.exp(log_mean * 12) == pytest.approx(1.12, rel=1e-12)


def test_log_params_expected_growth_matches_r() -> None:
    """E[g] = exp(mu + s^2/2); compounding 12 months of E[g] gives (1+r)."""
    r, sigma = 0.12, 0.18
    mu, s = monthly_log_params(r, sigma)
    assert np.exp(12 * (mu + s**2 / 2)) == pytest.approx(1 + r, rel=1e-12)


def test_zero_vol_matches_closed_form_and_loop() -> None:
    p, r, years = 10_000.0, 0.12, 20
    res = simulate(
        SimulationParams(
            monthly_sip=p,
            years_accumulate=years,
            expected_annual_return=r,
            annual_volatility=0.0,
            n_paths=3,
        )
    )
    final = res.balances[:, -1]
    i = (1 + r) ** (1 / 12) - 1
    n = years * 12
    # The recurrence (b + SIP) * g grows each SIP for the month it is paid in,
    # so the closed form is the annuity-due: P((1+i)^n - 1)/i * (1+i).
    closed = p * ((1 + i) ** n - 1) / i * (1 + i)
    loop = deterministic_loop(p, 0.0, years, r)
    np.testing.assert_allclose(final, closed, rtol=REL_TOL)
    np.testing.assert_allclose(res.balances[0], loop, rtol=REL_TOL)
    # every path is identical when sigma = 0
    assert np.all(res.balances == res.balances[0])


def test_zero_vol_stepup_matches_loop() -> None:
    p, stepup, years, r = 5_000.0, 0.10, 15, 0.11
    res = simulate(
        SimulationParams(
            monthly_sip=p,
            sip_stepup=stepup,
            years_accumulate=years,
            expected_annual_return=r,
            annual_volatility=0.0,
            n_paths=2,
        )
    )
    np.testing.assert_allclose(
        res.balances[0], deterministic_loop(p, stepup, years, r), rtol=REL_TOL
    )
    # Step-up applies at the start of each year: month 13 SIP is 10% bigger.
    assert res.contributions[11] == pytest.approx(p)
    assert res.contributions[12] == pytest.approx(p * 1.10)


def test_zero_vol_withdrawal_matches_loop() -> None:
    expected = np.array(
        deterministic_loop(20_000.0, 0.05, 10, 0.10, inflation=0.06, wd_years=10, wd_today=30_000.0)
    )
    res = simulate(
        SimulationParams(
            monthly_sip=20_000.0,
            sip_stepup=0.05,
            years_accumulate=10,
            expected_annual_return=0.10,
            annual_volatility=0.0,
            inflation=0.06,
            withdrawal=WithdrawalPlan(years=10, monthly_withdrawal_today=30_000.0),
            n_paths=2,
        )
    )
    np.testing.assert_allclose(res.balances[0], expected, rtol=REL_TOL, atol=1e-6)


def _params(seed: int) -> SimulationParams:
    return SimulationParams(
        monthly_sip=10_000,
        years_accumulate=5,
        expected_annual_return=0.12,
        annual_volatility=0.18,
        n_paths=500,
        seed=seed,
    )


def test_same_seed_identical_output() -> None:
    a = simulate(_params(7)).balances
    b = simulate(_params(7)).balances
    np.testing.assert_array_equal(a, b)


def test_different_seed_different_output() -> None:
    a = simulate(_params(7)).balances
    b = simulate(_params(8)).balances
    assert not np.array_equal(a, b)


def test_withdrawal_depletes_to_exactly_zero_and_stays() -> None:
    """Zero growth (g = 1) and withdrawals larger than the corpus."""
    n_months = 6
    growth = np.ones((1, n_months))
    contributions = np.array([100.0, 0, 0, 0, 0, 0])
    withdrawals = np.array([0.0, 60, 60, 60, 60, 60])
    balances, depleted, month = run_paths(growth, contributions, withdrawals)
    np.testing.assert_array_equal(balances[0], [100.0, 40.0, 0.0, 0.0, 0.0, 0.0])
    assert depleted[0]
    assert month[0] == 3


def test_withdrawal_depletion_via_simulate_with_zero_return() -> None:
    res = simulate(
        SimulationParams(
            monthly_sip=1_000,
            years_accumulate=1,
            expected_annual_return=0.0,
            annual_volatility=0.0,
            inflation=0.0,
            withdrawal=WithdrawalPlan(years=2, monthly_withdrawal_today=5_000),
            n_paths=4,
        )
    )
    # 12,000 corpus, 5,000/month -> 7,000, 2,000, then 0 forever.
    acc = 12
    np.testing.assert_allclose(res.balances[:, acc - 1], 12_000)
    np.testing.assert_allclose(res.balances[:, acc], 7_000)
    np.testing.assert_allclose(res.balances[:, acc + 1], 2_000)
    assert np.all(res.balances[:, acc + 2 :] == 0.0)
    assert res.depleted.all()
    assert np.all(res.depletion_month == acc + 3)


def test_no_depletion_without_withdrawals() -> None:
    res = simulate(_params(1))
    assert not res.depleted.any()
    assert np.all(res.balances > 0)


def test_output_shapes() -> None:
    params = SimulationParams(
        monthly_sip=10_000,
        years_accumulate=7,
        expected_annual_return=0.12,
        annual_volatility=0.18,
        withdrawal=WithdrawalPlan(years=3, monthly_withdrawal_today=10_000),
        n_paths=250,
    )
    res = simulate(params)
    total_months = (7 + 3) * MONTHS_PER_YEAR
    assert res.balances.shape == (250, total_months)
    assert res.contributions.shape == (total_months,)
    assert res.depleted.shape == (250,)
    bands = percentile_bands(res)
    assert bands.years == list(range(11))
    assert set(bands.nominal) == set(PERCENTILES)
    for p in PERCENTILES:
        assert len(bands.nominal[p]) == 11
        assert len(bands.real[p]) == 11
    assert bands.nominal[50][0] == 0.0


def test_percentiles_are_ordered() -> None:
    bands = percentile_bands(simulate(_params(3)))
    stacked = np.array([bands.nominal[p] for p in PERCENTILES])
    assert np.all(np.diff(stacked, axis=0) >= 0)


def test_mean_growth_close_to_expected_return() -> None:
    """Lump-sum check: the sample mean of 1-year growth is close to 1 + r."""
    params = SimulationParams(
        monthly_sip=1.0,
        years_accumulate=1,
        expected_annual_return=0.12,
        annual_volatility=0.18,
        n_paths=50_000,
    )
    res = simulate(params)
    # Only the first SIP is invested for the full 12 months; compare its growth.
    zero_vol = simulate(
        SimulationParams(
            monthly_sip=1.0,
            years_accumulate=1,
            expected_annual_return=0.12,
            annual_volatility=0.0,
            n_paths=1,
        )
    )
    ratio = res.balances[:, -1].mean() / zero_vol.balances[0, -1]
    assert ratio == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("bad", [dict(monthly_sip=0), dict(years_accumulate=0), dict(n_paths=0)])
def test_engine_rejects_invalid(bad: dict[str, float]) -> None:
    base: dict[str, float] = dict(
        monthly_sip=1_000,
        years_accumulate=1,
        expected_annual_return=0.1,
        annual_volatility=0.1,
        n_paths=10,
    )
    base.update(bad)
    with pytest.raises(ValueError):
        simulate(SimulationParams(**base))  # type: ignore[arg-type]


def test_performance_10k_paths_40_years() -> None:
    import time

    params = SimulationParams(
        monthly_sip=10_000,
        years_accumulate=40,
        expected_annual_return=0.12,
        annual_volatility=0.18,
        n_paths=10_000,
    )
    start = time.perf_counter()
    res = simulate(params)
    percentile_bands(res)
    assert time.perf_counter() - start < 2.0
