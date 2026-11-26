"""Tests for the historical data layer (yfinance always mocked)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from app.config import FALLBACK_ANNUAL_RETURN, FALLBACK_ANNUAL_VOLATILITY
from app.data.historical import (
    HistoricalDataService,
    annualise,
    estimate_from_prices,
    fetch_daily_close,
    monthly_log_returns,
)
from tests.conftest import make_price_frame

SetDownload = Callable[[Callable[..., pd.DataFrame]], None]


def test_annualise_known_series() -> None:
    rets = pd.Series([0.01, 0.03, -0.01, 0.01])
    mean, sigma = annualise(rets)
    expected_sigma = float(np.std(rets, ddof=1)) * np.sqrt(12)
    assert sigma == pytest.approx(expected_sigma)
    assert mean == pytest.approx(0.01 * 12 + 0.5 * expected_sigma**2)


def test_monthly_resample_uses_month_end() -> None:
    idx = pd.to_datetime(["2024-01-10", "2024-01-31", "2024-02-15", "2024-02-29", "2024-03-29"])
    close = pd.Series([90.0, 100.0, 105.0, 110.0, 121.0], index=idx)
    rets = monthly_log_returns(close)
    np.testing.assert_allclose(rets.to_numpy(), [np.log(1.1), np.log(1.1)])


def test_estimate_recovers_synthetic_parameters(set_download: SetDownload) -> None:
    set_download(lambda *a, **k: make_price_frame(annual_log_mean=0.10, annual_log_std=0.15))
    stats = estimate_from_prices(fetch_daily_close())
    assert 110 <= stats.n_observations <= 120  # ~10 years of month-ends
    assert stats.annual_volatility == pytest.approx(0.15, abs=0.03)
    assert stats.source == "live" and not stats.is_fallback
    assert stats.start_date is not None and stats.end_date == "2026-11-20"


def test_fetch_empty_frame_is_failure(set_download: SetDownload) -> None:
    set_download(lambda *a, **k: pd.DataFrame())
    svc_stats = HistoricalDataService(cache_file=Path("/nonexistent/x.json")).get_stats()
    assert svc_stats.is_fallback


def test_fallback_when_download_fails(tmp_path: Path) -> None:
    stats = HistoricalDataService(cache_file=tmp_path / "c.json").get_stats()
    assert stats.is_fallback and stats.source == "fallback"
    assert stats.annual_return == FALLBACK_ANNUAL_RETURN
    assert stats.annual_volatility == FALLBACK_ANNUAL_VOLATILITY
    assert stats.message and "fallback" in stats.message.lower()


def test_live_then_cache(tmp_path: Path, set_download: SetDownload) -> None:
    calls: list[Any] = []

    def ok(*a: Any, **k: Any) -> pd.DataFrame:
        calls.append(1)
        return make_price_frame()

    set_download(ok)
    svc = HistoricalDataService(cache_file=tmp_path / "c.json")
    first = svc.get_stats()
    second = svc.get_stats()
    assert first.source == "live"
    assert second.source == "cache" and not second.stale
    assert second.annual_return == pytest.approx(first.annual_return)
    assert len(calls) == 1
    assert (
        json.loads((tmp_path / "c.json").read_text())["stats"]["n_observations"]
        == first.n_observations
    )


def test_expired_cache_triggers_refresh(tmp_path: Path, set_download: SetDownload) -> None:
    set_download(lambda *a, **k: make_price_frame())
    svc = HistoricalDataService(cache_file=tmp_path / "c.json")
    svc.get_stats()
    raw = json.loads((tmp_path / "c.json").read_text())
    raw["cached_at"] = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
    (tmp_path / "c.json").write_text(json.dumps(raw))
    assert svc.get_stats().source == "live"


def test_stale_cache_used_when_refresh_fails(tmp_path: Path, set_download: SetDownload) -> None:
    set_download(lambda *a, **k: make_price_frame())
    HistoricalDataService(cache_file=tmp_path / "c.json").get_stats()
    raw = json.loads((tmp_path / "c.json").read_text())
    raw["cached_at"] = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    (tmp_path / "c.json").write_text(json.dumps(raw))

    def boom(*a: Any, **k: Any) -> pd.DataFrame:
        raise ConnectionError("down")

    set_download(boom)
    stats = HistoricalDataService(cache_file=tmp_path / "c.json").get_stats()
    assert stats.source == "cache" and stats.stale and not stats.is_fallback
    assert stats.message and "failed" in stats.message


def test_failed_fetch_not_retried_immediately(
    tmp_path: Path, mock_yfinance: list[dict[str, Any]]
) -> None:
    svc = HistoricalDataService(cache_file=tmp_path / "c.json")
    svc.get_stats()
    svc.get_stats()
    assert len(mock_yfinance) == 1


def test_corrupt_cache_is_ignored(tmp_path: Path) -> None:
    (tmp_path / "c.json").write_text("{not json")
    assert HistoricalDataService(cache_file=tmp_path / "c.json").get_stats().is_fallback
