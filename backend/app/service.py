"""Glue between the HTTP schemas, the data layer and the pure engine.

Keeps ``main.py`` limited to routing.
"""

from __future__ import annotations

import time
from dataclasses import asdict

import numpy as np

from app.config import MONTHS_PER_YEAR
from app.data.historical import HistoricalDataService, HistoricalStats
from app.engine.metrics import (
    corpus_stats,
    depletion_probability,
    goal_month,
    goal_success_probability,
    percentile_bands,
    real_value,
    total_invested,
)
from app.engine.simulate import (
    FloatArray,
    SimulationParams,
    WithdrawalPlan,
    monthly_log_params,
    simulate,
)
from app.schemas import (
    Assumptions,
    AssumptionSource,
    Bands,
    CorpusStatsModel,
    CorpusSummary,
    HistoricalStatsResponse,
    SimulateRequest,
    SimulateResponse,
    Summary,
)


def historical_to_response(stats: HistoricalStats) -> HistoricalStatsResponse:
    return HistoricalStatsResponse(**asdict(stats))


def _corpus_summary(values: FloatArray, months: int, inflation: float) -> CorpusSummary:
    nominal = corpus_stats(values)
    real = corpus_stats(np.asarray(real_value(values, months, inflation)))
    return CorpusSummary(
        nominal=CorpusStatsModel(**asdict(nominal)),
        real=CorpusStatsModel(**asdict(real)),
    )


def resolve_assumptions(
    req: SimulateRequest, historical: HistoricalDataService
) -> tuple[float, float, AssumptionSource, AssumptionSource, HistoricalStats | None]:
    """Pick return/volatility: user override if given, else the historical estimate."""
    stats: HistoricalStats | None = None
    if req.expected_annual_return is None or req.annual_volatility is None:
        stats = historical.get_stats()
    hist_source: AssumptionSource = (
        "fallback" if stats is not None and stats.is_fallback else "historical"
    )

    r_src: AssumptionSource
    s_src: AssumptionSource
    if req.expected_annual_return is not None:
        r, r_src = req.expected_annual_return, "override"
    else:
        assert stats is not None
        r, r_src = stats.annual_return, hist_source
    if req.annual_volatility is not None:
        s, s_src = req.annual_volatility, "override"
    else:
        assert stats is not None
        s, s_src = stats.annual_volatility, hist_source
    return r, s, r_src, s_src, stats


def run_simulation(req: SimulateRequest, historical: HistoricalDataService) -> SimulateResponse:
    """Resolve assumptions, run the engine and assemble the response (input pre-validated)."""
    started = time.perf_counter()
    r, sigma, r_src, s_src, stats = resolve_assumptions(req, historical)

    wd = req.withdrawal_phase
    params = SimulationParams(
        monthly_sip=req.monthly_sip,
        sip_stepup=req.sip_stepup_pct,
        years_accumulate=req.years_accumulate,
        expected_annual_return=r,
        annual_volatility=sigma,
        inflation=req.inflation_pct,
        withdrawal=(
            WithdrawalPlan(
                years=wd.years_withdraw,
                monthly_withdrawal_today=wd.monthly_withdrawal_today_rupees,
            )
            if wd is not None
            else None
        ),
        n_paths=req.n_paths,
        seed=req.seed,
    )
    result = simulate(params)
    bands = percentile_bands(result)

    final = result.balances[:, -1]
    g_month = goal_month(result)
    at_goal = result.balances[:, g_month - 1]

    retirement: CorpusSummary | None = None
    depl_prob: float | None = None
    median_depl_year: float | None = None
    scheduled_wd: float | None = None
    if wd is not None:
        retirement = _corpus_summary(at_goal, g_month, req.inflation_pct)
        depl_prob = depletion_probability(result.depleted)
        scheduled_wd = float(result.withdrawals.sum())
        if result.depleted.any():
            months = result.depletion_month[result.depleted]
            median_depl_year = float(np.median(months)) / MONTHS_PER_YEAR

    log_mean, log_std = monthly_log_params(r, sigma)
    response = SimulateResponse(
        years=bands.years,
        accumulation_years=req.years_accumulate,
        horizon_years=params.total_months // MONTHS_PER_YEAR,
        bands=Bands(
            nominal={f"p{p}": v for p, v in bands.nominal.items()},
            real={f"p{p}": v for p, v in bands.real.items()},
        ),
        summary=Summary(
            total_invested=total_invested(result),
            final_corpus=_corpus_summary(final, params.total_months, req.inflation_pct),
            corpus_at_retirement=retirement,
            total_withdrawal_scheduled=scheduled_wd,
            median_depletion_year=median_depl_year,
        ),
        goal_amount_inr=req.goal_amount_inr,
        goal_year=g_month // MONTHS_PER_YEAR,
        goal_success_probability=(
            goal_success_probability(at_goal, req.goal_amount_inr)
            if req.goal_amount_inr is not None
            else None
        ),
        depletion_probability=depl_prob,
        assumptions=Assumptions(
            expected_annual_return=r,
            annual_volatility=sigma,
            return_source=r_src,
            volatility_source=s_src,
            inflation_pct=req.inflation_pct,
            monthly_log_mean=log_mean,
            monthly_log_std=log_std,
            n_paths=req.n_paths,
            seed=req.seed,
            historical=historical_to_response(stats) if stats is not None else None,
        ),
        elapsed_ms=0.0,
    )
    response.elapsed_ms = (time.perf_counter() - started) * 1000
    return response
