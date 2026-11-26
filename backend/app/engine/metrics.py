"""Summary statistics computed from a :class:`SimulationResult`.

Pure NumPy, no web imports.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.config import MONTHS_PER_YEAR, PERCENTILES
from app.engine.simulate import BoolArray, FloatArray, SimulationResult, deflator


@dataclass(frozen=True)
class PercentileBands:
    """Year-end percentile bands.

    ``years`` runs ``0 .. total_years``; year 0 is today (balance 0).
    ``nominal[p]`` and ``real[p]`` have the same length as ``years``.
    """

    years: list[int]
    nominal: dict[int, list[float]]
    real: dict[int, list[float]]


@dataclass(frozen=True)
class CorpusStats:
    median: float
    mean: float
    p5: float
    p95: float


def year_end_balances(balances: FloatArray) -> FloatArray:
    """Balances at each year end, with a leading zero column for today.

    Input shape ``(n_paths, months)``; output ``(n_paths, months // 12 + 1)``.
    """
    n_paths, n_months = balances.shape
    year_end_cols = np.arange(MONTHS_PER_YEAR - 1, n_months, MONTHS_PER_YEAR)
    out = np.zeros((n_paths, year_end_cols.size + 1))
    out[:, 1:] = balances[:, year_end_cols]
    return out


def percentile_bands(
    result: SimulationResult, percentiles: tuple[int, ...] = PERCENTILES
) -> PercentileBands:
    """Cross-sectional percentiles of nominal and real balance at every year end.

    Real values divide nominal by ``(1 + inflation)^years``. Because the
    deflator is the same for every path, real percentiles are simply the
    nominal percentiles deflated.
    """
    yearly = year_end_balances(result.balances)
    n_years = yearly.shape[1] - 1
    q = np.percentile(yearly, percentiles, axis=0)  # (len(percentiles), n_years + 1)
    defl = deflator(n_years * MONTHS_PER_YEAR, result.params.inflation)[::MONTHS_PER_YEAR]
    nominal = {p: q[i].tolist() for i, p in enumerate(percentiles)}
    real = {p: (q[i] / defl).tolist() for i, p in enumerate(percentiles)}
    return PercentileBands(years=list(range(n_years + 1)), nominal=nominal, real=real)


def corpus_stats(values: FloatArray) -> CorpusStats:
    """Median, mean and 5th/95th percentile of a 1-D array of corpus values."""
    p5, p50, p95 = np.percentile(values, [5, 50, 95])
    return CorpusStats(median=float(p50), mean=float(np.mean(values)), p5=float(p5), p95=float(p95))


def goal_month(result: SimulationResult) -> int:
    """1-based month at which the goal is evaluated: end of accumulation.

    Without a withdrawal phase this is also the end of the horizon.
    """
    return result.params.accumulation_months


def goal_success_probability(balances_at_goal: FloatArray, goal_amount: float) -> float:
    """Share of paths whose balance at the goal date is ``>= goal_amount``."""
    if balances_at_goal.size == 0:
        raise ValueError("no paths to evaluate")
    return float(np.mean(balances_at_goal >= goal_amount))


def depletion_probability(depleted: BoolArray | None) -> float:
    """Share of paths that ran out of money. ``0.0`` when there is no withdrawal phase."""
    if depleted is None or depleted.size == 0:
        return 0.0
    return float(np.mean(depleted))


def total_invested(result: SimulationResult) -> float:
    """Sum of all nominal SIP contributions (deterministic, identical for every path)."""
    return float(result.contributions.sum())


def real_value(nominal: FloatArray | float, months: int, inflation: float) -> FloatArray | float:
    """Deflate a nominal amount observed ``months`` from today into today's rupees."""
    factor: float = float((1.0 + inflation) ** (months / MONTHS_PER_YEAR))
    return nominal / factor
