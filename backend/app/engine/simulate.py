"""Monte Carlo engine for SIP accumulation and retirement withdrawals.

Pure NumPy. Nothing in this module knows about HTTP, FastAPI or Pydantic so
it can be unit tested and reused on its own.

Model
-----
Monthly log returns are i.i.d. normal::

    log_mean = ln(1 + r) / 12 - sigma^2 / (2 * 12)
    log_std  = sigma / sqrt(12)
    g_t      = exp(log_mean + log_std * Z_t),   Z_t ~ N(0, 1)

so the *median* annual growth is ``(1 + r) * exp(-sigma^2 / 2)`` and, with
``sigma = 0``, every month grows by exactly ``(1 + r)^(1/12)``.

Accumulation (months ``t = 1 .. N_acc``)::

    SIP_t     = P * (1 + stepup)^(year_index)
    balance_t = (balance_{t-1} + SIP_t) * g_t

Withdrawal (months ``t = N_acc + 1 .. N_acc + N_wd``)::

    W_t       = W_today * (1 + inflation)^(year_index)
    balance_t = max(balance_{t-1} - W_t, 0) * g_t

``year_index`` is ``(t - 1) // 12`` for SIPs (the SIP year) and the number of
whole years since *today* for withdrawals, because the withdrawal is stated
in today's rupees. A path whose balance hits zero stays at zero.

All amounts are nominal; real values are obtained by dividing by
``(1 + inflation)^(t / 12)``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from app.config import DEFAULT_N_PATHS, DEFAULT_SEED, MONTHS_PER_YEAR

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class WithdrawalPlan:
    """Retirement phase that starts right after accumulation ends."""

    years: int
    monthly_withdrawal_today: float


@dataclass(frozen=True)
class SimulationParams:
    """Inputs to :func:`simulate`. All rates are decimals (0.12 = 12%)."""

    monthly_sip: float
    years_accumulate: int
    expected_annual_return: float
    annual_volatility: float
    sip_stepup: float = 0.0
    inflation: float = 0.06
    withdrawal: WithdrawalPlan | None = None
    n_paths: int = DEFAULT_N_PATHS
    seed: int = DEFAULT_SEED

    @property
    def accumulation_months(self) -> int:
        return self.years_accumulate * MONTHS_PER_YEAR

    @property
    def withdrawal_months(self) -> int:
        return 0 if self.withdrawal is None else self.withdrawal.years * MONTHS_PER_YEAR

    @property
    def total_months(self) -> int:
        return self.accumulation_months + self.withdrawal_months


@dataclass(frozen=True)
class SimulationResult:
    """Raw simulation output.

    Attributes:
        balances: nominal balance at the end of every month, shape
            ``(n_paths, total_months)``. Column ``t - 1`` is month ``t``.
        contributions: SIP paid in each month, shape ``(total_months,)``
            (zero during withdrawal).
        withdrawals: scheduled withdrawal in each month, shape
            ``(total_months,)`` (zero during accumulation).
        depleted: ``True`` for paths that ran out of money, shape ``(n_paths,)``.
        depletion_month: 1-based month in which a path first hit zero, or
            ``-1`` if it never did, shape ``(n_paths,)``.
        params: the inputs that produced this result.
    """

    balances: FloatArray
    contributions: FloatArray
    withdrawals: FloatArray
    depleted: BoolArray
    depletion_month: npt.NDArray[np.int64]
    params: SimulationParams


def monthly_log_params(annual_return: float, annual_volatility: float) -> tuple[float, float]:
    """Convert annual arithmetic return and volatility to monthly log-normal params.

    ``log_mean = ln(1 + r)/12 - sigma^2/24`` and ``log_std = sigma/sqrt(12)``.
    The ``-sigma^2/24`` drift correction keeps ``E[g]^12 ~= 1 + r`` so the
    expected (arithmetic) growth matches the stated annual return.
    """
    if annual_return <= -1.0:
        raise ValueError("annual_return must be greater than -100%")
    if annual_volatility < 0.0:
        raise ValueError("annual_volatility must be non-negative")
    log_mean = np.log1p(annual_return) / MONTHS_PER_YEAR - annual_volatility**2 / (
        2 * MONTHS_PER_YEAR
    )
    log_std = annual_volatility / np.sqrt(MONTHS_PER_YEAR)
    return float(log_mean), float(log_std)


def growth_factors(
    n_paths: int,
    n_months: int,
    annual_return: float,
    annual_volatility: float,
    seed: int,
) -> FloatArray:
    """Sample a ``(n_paths, n_months)`` matrix of monthly gross growth factors.

    Each entry is ``exp(log_mean + log_std * Z)`` with ``Z`` standard normal,
    drawn from ``numpy.random.default_rng(seed)`` so results are reproducible.
    The exponent is computed in place to avoid a second large allocation.
    """
    log_mean, log_std = monthly_log_params(annual_return, annual_volatility)
    rng = np.random.default_rng(seed)
    g = rng.standard_normal((n_paths, n_months))
    g *= log_std
    g += log_mean
    np.exp(g, out=g)
    return g


def sip_schedule(monthly_sip: float, sip_stepup: float, years: int) -> FloatArray:
    """Monthly SIP amounts with an annual step-up applied at the start of each year.

    ``SIP_t = monthly_sip * (1 + sip_stepup)^((t - 1) // 12)`` for
    ``t = 1 .. years * 12``.
    """
    year_index = np.arange(years * MONTHS_PER_YEAR) // MONTHS_PER_YEAR
    return monthly_sip * np.power(1.0 + sip_stepup, year_index, dtype=np.float64)


def withdrawal_schedule(
    monthly_withdrawal_today: float,
    inflation: float,
    start_month: int,
    years: int,
) -> FloatArray:
    """Monthly withdrawals in nominal rupees, indexed to inflation each year.

    The withdrawal is stated in today's money, so the inflation exponent is
    the whole number of years elapsed since *today* (not since retirement):
    ``W_t = W_today * (1 + inflation)^((t - 1) // 12)`` for months
    ``t = start_month + 1 .. start_month + years * 12``.
    """
    months = np.arange(start_month, start_month + years * MONTHS_PER_YEAR)
    year_index = months // MONTHS_PER_YEAR
    return monthly_withdrawal_today * np.power(1.0 + inflation, year_index, dtype=np.float64)


def run_paths(
    growth: FloatArray,
    contributions: FloatArray,
    withdrawals: FloatArray,
) -> tuple[FloatArray, BoolArray, npt.NDArray[np.int64]]:
    """Evolve every path through the cash-flow schedule, in place.

    For each month ``t`` (vectorised across all paths)::

        balance_t = max(balance_{t-1} + contribution_t - withdrawal_t, 0) * g_t

    Only one of ``contribution_t`` / ``withdrawal_t`` is non-zero in any month.
    The ``growth`` matrix is overwritten with balances to halve peak memory
    (important for 50,000 paths x 80 years). The Python loop is over months
    only (at most 960 iterations), never over paths.

    Returns:
        ``(balances, depleted, depletion_month)``.
    """
    n_paths, n_months = growth.shape
    if contributions.shape != (n_months,) or withdrawals.shape != (n_months,):
        raise ValueError("cash-flow schedules must have one entry per month")

    balance = np.zeros(n_paths)
    depletion_month = np.full(n_paths, -1, dtype=np.int64)
    for t in range(n_months):
        balance += contributions[t] - withdrawals[t]
        if withdrawals[t] > 0.0:
            hit = balance <= 0.0
            newly = hit & (depletion_month < 0)
            depletion_month[newly] = t + 1
            np.maximum(balance, 0.0, out=balance)
        balance *= growth[:, t]
        growth[:, t] = balance
    return growth, depletion_month >= 0, depletion_month


def simulate(params: SimulationParams) -> SimulationResult:
    """Run the full Monte Carlo simulation described in the module docstring."""
    if params.monthly_sip <= 0:
        raise ValueError("monthly_sip must be positive")
    if params.years_accumulate < 1:
        raise ValueError("years_accumulate must be at least 1")
    if params.n_paths < 1:
        raise ValueError("n_paths must be at least 1")

    n_acc = params.accumulation_months
    n_total = params.total_months

    contributions = np.zeros(n_total)
    contributions[:n_acc] = sip_schedule(
        params.monthly_sip, params.sip_stepup, params.years_accumulate
    )
    withdrawals = np.zeros(n_total)
    if params.withdrawal is not None:
        withdrawals[n_acc:] = withdrawal_schedule(
            params.withdrawal.monthly_withdrawal_today,
            params.inflation,
            start_month=n_acc,
            years=params.withdrawal.years,
        )

    growth = growth_factors(
        params.n_paths,
        n_total,
        params.expected_annual_return,
        params.annual_volatility,
        params.seed,
    )
    balances, depleted, depletion_month = run_paths(growth, contributions, withdrawals)
    return SimulationResult(
        balances=balances,
        contributions=contributions,
        withdrawals=withdrawals,
        depleted=depleted,
        depletion_month=depletion_month,
        params=params,
    )


def deflator(n_months: int, inflation: float) -> FloatArray:
    """``(1 + inflation)^(t / 12)`` for ``t = 0 .. n_months``; divide by it for real values."""
    t = np.arange(n_months + 1, dtype=np.float64)
    return np.power(1.0 + inflation, t / MONTHS_PER_YEAR)
