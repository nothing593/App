"""Historical Nifty 50 return assumptions from yfinance, with disk caching.

Pipeline:

1. Download ``^NSEI`` daily closes for the last ``HISTORY_YEARS`` years.
2. Resample to month-end and take monthly log returns ``ln(P_t / P_{t-1})``.
3. Annualise::

       sigma_annual = std(monthly_log) * sqrt(12)
       mean_annual  = mean(monthly_log) * 12 + 0.5 * sigma_annual^2

   The ``+ sigma^2/2`` term converts the log (geometric) mean back into an
   arithmetic expected return, which is what the engine's
   ``expected_annual_return`` expects.
4. Cache the result as JSON with a timestamp; refresh after 24 hours.

If the download fails we never fail silently: we use a stale cache if one
exists, otherwise the documented fallback (r = 12%, sigma = 18%), and the
returned :class:`HistoricalStats` says which one was used and why.

yfinance is an unofficial, free Yahoo Finance scraper. Past returns do not
predict future returns.
"""

from __future__ import annotations

import json
import logging
import math
import threading
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import yfinance as yf

from app.config import (
    CACHE_FILE,
    CACHE_MAX_AGE_HOURS,
    DOWNLOAD_TIMEOUT_SECONDS,
    FAILED_FETCH_RETRY_MINUTES,
    FALLBACK_ANNUAL_RETURN,
    FALLBACK_ANNUAL_VOLATILITY,
    HISTORY_YEARS,
    MIN_MONTHLY_OBSERVATIONS,
    MONTHS_PER_YEAR,
    NIFTY_TICKER,
)

logger = logging.getLogger(__name__)

Source = Literal["live", "cache", "fallback"]


class HistoricalDataError(RuntimeError):
    """Raised when prices cannot be downloaded or are unusable."""


@dataclass(frozen=True)
class HistoricalStats:
    """Annualised return assumptions and where they came from."""

    ticker: str
    annual_return: float
    annual_volatility: float
    start_date: str | None
    end_date: str | None
    n_observations: int
    source: Source
    fetched_at: str
    is_fallback: bool
    stale: bool = False
    message: str | None = None


def fetch_daily_close(ticker: str = NIFTY_TICKER, years: int = HISTORY_YEARS) -> pd.Series:
    """Download daily closing prices via yfinance.

    yfinance often returns an empty frame instead of raising on network
    errors, so emptiness is treated as a failure too.
    """
    try:
        df = yf.download(
            ticker,
            period=f"{years}y",
            interval="1d",
            auto_adjust=False,
            progress=False,
            threads=False,
            timeout=DOWNLOAD_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # yfinance raises many exception types
        raise HistoricalDataError(f"yfinance download failed: {exc}") from exc
    if df is None or len(df) == 0 or "Close" not in df:
        raise HistoricalDataError(f"yfinance returned no data for {ticker}")
    close = df["Close"]
    if isinstance(close, pd.DataFrame):  # newer yfinance returns MultiIndex columns
        close = close.iloc[:, 0]
    close = close.dropna()
    if close.empty:
        raise HistoricalDataError(f"no closing prices for {ticker}")
    return pd.Series(close.to_numpy(dtype=float), index=pd.to_datetime(close.index), name="close")


def monthly_log_returns(daily_close: pd.Series) -> pd.Series:
    """Month-end resample followed by ``ln(P_t / P_{t-1})``."""
    month_end = daily_close.resample("ME").last().dropna()
    ratio = (month_end / month_end.shift(1)).dropna()
    return pd.Series(np.log(ratio.to_numpy()), index=ratio.index)


def annualise(monthly_log: pd.Series) -> tuple[float, float]:
    """Return ``(arithmetic annual mean, annual volatility)`` from monthly log returns.

    ``sigma = std * sqrt(12)``; ``mean = mean_log * 12 + sigma^2 / 2``.
    Uses the sample standard deviation (``ddof=1``).
    """
    sigma = float(monthly_log.std(ddof=1)) * math.sqrt(MONTHS_PER_YEAR)
    mean = float(monthly_log.mean()) * MONTHS_PER_YEAR + 0.5 * sigma**2
    return mean, sigma


def estimate_from_prices(daily_close: pd.Series, ticker: str = NIFTY_TICKER) -> HistoricalStats:
    """Turn daily closes into a :class:`HistoricalStats` (source ``live``)."""
    rets = monthly_log_returns(daily_close)
    if len(rets) < MIN_MONTHLY_OBSERVATIONS:
        raise HistoricalDataError(
            f"only {len(rets)} monthly returns; need at least {MIN_MONTHLY_OBSERVATIONS}"
        )
    mean, sigma = annualise(rets)
    if not (math.isfinite(mean) and math.isfinite(sigma)):
        raise HistoricalDataError("non-finite estimate")
    return HistoricalStats(
        ticker=ticker,
        annual_return=mean,
        annual_volatility=sigma,
        start_date=daily_close.index[0].date().isoformat(),
        end_date=daily_close.index[-1].date().isoformat(),
        n_observations=len(rets),
        source="live",
        fetched_at=_now().isoformat(),
        is_fallback=False,
    )


def fallback_stats(reason: str) -> HistoricalStats:
    """Documented default used when no historical data is available."""
    return HistoricalStats(
        ticker=NIFTY_TICKER,
        annual_return=FALLBACK_ANNUAL_RETURN,
        annual_volatility=FALLBACK_ANNUAL_VOLATILITY,
        start_date=None,
        end_date=None,
        n_observations=0,
        source="fallback",
        fetched_at=_now().isoformat(),
        is_fallback=True,
        message=(
            f"Historical data unavailable ({reason}). Using fallback defaults: "
            f"return {FALLBACK_ANNUAL_RETURN:.0%}, volatility {FALLBACK_ANNUAL_VOLATILITY:.0%}."
        ),
    )


def _now() -> datetime:
    return datetime.now(UTC)


class HistoricalDataService:
    """Fetches, caches and serves historical stats. Thread safe.

    Args:
        cache_file: where the JSON cache lives.
        max_age: refresh the cache when it is older than this.
        fetcher: function returning daily closes (injectable for tests).
    """

    def __init__(
        self,
        cache_file: Path = CACHE_FILE,
        max_age: timedelta = timedelta(hours=CACHE_MAX_AGE_HOURS),
        retry_after_failure: timedelta = timedelta(minutes=FAILED_FETCH_RETRY_MINUTES),
    ) -> None:
        self.cache_file = cache_file
        self.max_age = max_age
        self.retry_after_failure = retry_after_failure
        self._lock = threading.Lock()
        self._last_failure: tuple[datetime, HistoricalStats] | None = None

    def get_stats(self, force_refresh: bool = False) -> HistoricalStats:
        """Return fresh cache, else a live download, else stale cache, else fallback."""
        with self._lock:
            cached, cached_at = self._read_cache()
            now = _now()
            if (
                cached is not None
                and cached_at is not None
                and not force_refresh
                and now - cached_at < self.max_age
            ):
                return replace(cached, source="cache", stale=False)

            if (
                self._last_failure is not None
                and not force_refresh
                and now - self._last_failure[0] < self.retry_after_failure
            ):
                return self._last_failure[1]

            try:
                stats = estimate_from_prices(fetch_daily_close())
            except Exception as exc:
                logger.warning("Historical data fetch failed: %s", exc)
                result = self._degraded(cached, str(exc))
                self._last_failure = (now, result)
                return result

            self._last_failure = None
            self._write_cache(stats)
            return stats

    @staticmethod
    def _degraded(cached: HistoricalStats | None, reason: str) -> HistoricalStats:
        if cached is not None:
            return replace(
                cached,
                source="cache",
                stale=True,
                message=(
                    f"Live refresh failed ({reason}); using cached data from {cached.fetched_at}."
                ),
            )
        return fallback_stats(reason)

    def _read_cache(self) -> tuple[HistoricalStats | None, datetime | None]:
        try:
            raw = json.loads(self.cache_file.read_text())
            stats = HistoricalStats(**raw["stats"])
            return stats, datetime.fromisoformat(raw["cached_at"])
        except FileNotFoundError:
            return None, None
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("Ignoring unreadable cache %s: %s", self.cache_file, exc)
            return None, None

    def _write_cache(self, stats: HistoricalStats) -> None:
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {"cached_at": _now().isoformat(), "stats": asdict(stats)}
            tmp = self.cache_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2))
            tmp.replace(self.cache_file)
        except OSError as exc:
            logger.warning("Could not write cache %s: %s", self.cache_file, exc)
