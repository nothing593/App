"""Pydantic v2 request and response models for the HTTP API.

All rates are decimals (``0.06`` means 6%). All rupee amounts are INR.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.config import (
    DEFAULT_INFLATION,
    DEFAULT_N_PATHS,
    DEFAULT_SEED,
    DEFAULT_SIP_STEPUP,
    MAX_ANNUAL_RETURN,
    MAX_ANNUAL_VOLATILITY,
    MAX_GOAL_INR,
    MAX_INFLATION,
    MAX_MONTHLY_SIP_INR,
    MAX_MONTHLY_WITHDRAWAL_INR,
    MAX_N_PATHS,
    MAX_SIP_STEPUP,
    MAX_YEARS,
    MIN_ANNUAL_RETURN,
    MIN_N_PATHS,
    MIN_YEARS,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WithdrawalPhase(StrictModel):
    years_withdraw: int = Field(ge=MIN_YEARS, le=MAX_YEARS)
    monthly_withdrawal_today_rupees: float = Field(
        gt=0,
        le=MAX_MONTHLY_WITHDRAWAL_INR,
        description="Monthly withdrawal in today's rupees; indexed to inflation every year.",
    )


class SimulateRequest(StrictModel):
    monthly_sip: float = Field(gt=0, le=MAX_MONTHLY_SIP_INR)
    sip_stepup_pct: float = Field(
        default=DEFAULT_SIP_STEPUP,
        ge=0,
        le=MAX_SIP_STEPUP,
        description="Annual SIP increase as a decimal, applied at the start of each year.",
    )
    years_accumulate: int = Field(ge=MIN_YEARS, le=MAX_YEARS)
    expected_annual_return: float | None = Field(
        default=None,
        ge=MIN_ANNUAL_RETURN,
        le=MAX_ANNUAL_RETURN,
        description="Arithmetic annual return. Omit to use the Nifty 50 historical estimate.",
    )
    annual_volatility: float | None = Field(
        default=None,
        ge=0,
        le=MAX_ANNUAL_VOLATILITY,
        description="Annual volatility. Omit to use the Nifty 50 historical estimate.",
    )
    inflation_pct: float = Field(default=DEFAULT_INFLATION, ge=0, le=MAX_INFLATION)
    withdrawal_phase: WithdrawalPhase | None = None
    goal_amount_inr: float | None = Field(
        default=None,
        ge=0,
        le=MAX_GOAL_INR,
        description="Nominal target corpus at the end of accumulation.",
    )
    n_paths: int = Field(default=DEFAULT_N_PATHS, ge=MIN_N_PATHS, le=MAX_N_PATHS)
    seed: int = Field(default=DEFAULT_SEED, ge=0, le=2**32 - 1)


class HistoricalStatsResponse(BaseModel):
    ticker: str
    annual_return: float
    annual_volatility: float
    start_date: str | None
    end_date: str | None
    n_observations: int
    source: Literal["live", "cache", "fallback"]
    fetched_at: str
    is_fallback: bool
    stale: bool
    message: str | None


AssumptionSource = Literal["historical", "fallback", "override"]


class Assumptions(BaseModel):
    expected_annual_return: float
    annual_volatility: float
    return_source: AssumptionSource
    volatility_source: AssumptionSource
    inflation_pct: float
    monthly_log_mean: float
    monthly_log_std: float
    n_paths: int
    seed: int
    historical: HistoricalStatsResponse | None = Field(
        description="The historical estimate consulted (null when both values were overridden)."
    )


class Bands(BaseModel):
    """Keys are ``p5``, ``p10``, ``p25``, ``p50``, ``p75``, ``p90``, ``p95``.

    Each list has one value per year end, starting at year 0 (today).
    """

    nominal: dict[str, list[float]]
    real: dict[str, list[float]]


class CorpusStatsModel(BaseModel):
    median: float
    mean: float
    p5: float
    p95: float


class CorpusSummary(BaseModel):
    nominal: CorpusStatsModel
    real: CorpusStatsModel


class Summary(BaseModel):
    total_invested: float
    final_corpus: CorpusSummary
    corpus_at_retirement: CorpusSummary | None = Field(
        description="Corpus at the end of accumulation (only with a withdrawal phase)."
    )
    total_withdrawal_scheduled: float | None
    median_depletion_year: float | None = Field(
        description="Median year (from today) in which depleted paths ran out; null if none did."
    )


class SimulateResponse(BaseModel):
    years: list[int]
    accumulation_years: int
    horizon_years: int
    bands: Bands
    summary: Summary
    goal_amount_inr: float | None
    goal_year: int
    goal_success_probability: float | None
    depletion_probability: float | None
    assumptions: Assumptions
    elapsed_ms: float


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
