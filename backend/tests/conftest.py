"""Shared fixtures. yfinance is always mocked: tests never touch the network."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yfinance


def make_price_frame(
    years: int = 10, annual_log_mean: float = 0.10, annual_log_std: float = 0.15, seed: int = 0
) -> pd.DataFrame:
    """Synthetic daily closes shaped like ``yfinance.download`` output (MultiIndex columns)."""
    idx = pd.bdate_range(end="2026-11-20", periods=years * 252)
    rng = np.random.default_rng(seed)
    daily = rng.normal(annual_log_mean / 252, annual_log_std / np.sqrt(252), len(idx))
    close = 10_000 * np.exp(np.cumsum(daily))
    cols = pd.MultiIndex.from_tuples([("Close", "^NSEI"), ("Open", "^NSEI")])
    return pd.DataFrame(np.column_stack([close, close]), index=idx, columns=cols)


@pytest.fixture(autouse=True)
def mock_yfinance(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[dict[str, Any]]]:
    """By default yfinance.download fails; record every call."""
    calls: list[dict[str, Any]] = []

    def failing_download(*args: Any, **kwargs: Any) -> pd.DataFrame:
        calls.append(kwargs)
        raise ConnectionError("network disabled in tests")

    monkeypatch.setattr(yfinance, "download", failing_download)
    yield calls


@pytest.fixture
def set_download(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[..., pd.DataFrame]], None]:
    """Replace the mocked yfinance.download with a custom function."""

    def _set(fn: Callable[..., pd.DataFrame]) -> None:
        monkeypatch.setattr(yfinance, "download", fn)

    return _set
