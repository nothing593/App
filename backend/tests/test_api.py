"""HTTP API tests. yfinance is mocked (see conftest)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import FALLBACK_ANNUAL_RETURN, FALLBACK_ANNUAL_VOLATILITY, PERCENTILES
from app.data.historical import HistoricalDataService
from app.main import create_app
from tests.conftest import make_price_frame

VALID: dict[str, Any] = {
    "monthly_sip": 10_000,
    "sip_stepup_pct": 0.10,
    "years_accumulate": 20,
    "inflation_pct": 0.06,
    "goal_amount_inr": 1e7,
    "n_paths": 2_000,
}

TOP_LEVEL_KEYS = {
    "years",
    "accumulation_years",
    "horizon_years",
    "bands",
    "summary",
    "goal_amount_inr",
    "goal_year",
    "goal_success_probability",
    "depletion_probability",
    "assumptions",
    "elapsed_ms",
}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(HistoricalDataService(cache_file=tmp_path / "cache.json")))


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_valid_request_returns_all_keys(client: TestClient) -> None:
    r = client.post("/simulate", json=VALID)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == TOP_LEVEL_KEYS
    assert set(body["bands"]["nominal"]) == {f"p{p}" for p in PERCENTILES}
    assert set(body["bands"]["real"]) == {f"p{p}" for p in PERCENTILES}
    assert len(body["years"]) == 21
    assert all(len(v) == 21 for v in body["bands"]["nominal"].values())
    s = body["summary"]
    assert {"total_invested", "final_corpus", "corpus_at_retirement"} <= set(s)
    assert set(s["final_corpus"]) == {"nominal", "real"}
    assert set(s["final_corpus"]["nominal"]) == {"median", "mean", "p5", "p95"}
    assert 0.0 <= body["goal_success_probability"] <= 1.0
    assert body["depletion_probability"] is None
    a = body["assumptions"]
    assert a["return_source"] == "fallback" and a["volatility_source"] == "fallback"
    assert a["expected_annual_return"] == FALLBACK_ANNUAL_RETURN
    assert a["historical"]["is_fallback"] is True


def test_total_invested_with_stepup(client: TestClient) -> None:
    body = client.post("/simulate", json={**VALID, "years_accumulate": 2}).json()
    assert body["summary"]["total_invested"] == pytest.approx(12 * 10_000 + 12 * 11_000)


def test_override_assumptions(client: TestClient, mock_yfinance: list[Any]) -> None:
    body = client.post(
        "/simulate", json={**VALID, "expected_annual_return": 0.1, "annual_volatility": 0.2}
    ).json()
    a = body["assumptions"]
    assert a["return_source"] == "override" and a["volatility_source"] == "override"
    assert a["historical"] is None
    assert mock_yfinance == []  # no fetch needed when both are overridden


def test_partial_override(client: TestClient) -> None:
    a = client.post("/simulate", json={**VALID, "annual_volatility": 0.25}).json()["assumptions"]
    assert a["volatility_source"] == "override" and a["annual_volatility"] == 0.25
    assert a["return_source"] == "fallback"


def test_withdrawal_phase(client: TestClient) -> None:
    body = client.post(
        "/simulate",
        json={
            **VALID,
            "withdrawal_phase": {"years_withdraw": 25, "monthly_withdrawal_today_rupees": 50_000},
        },
    ).json()
    assert body["horizon_years"] == 45
    assert len(body["years"]) == 46
    assert body["goal_year"] == 20
    assert 0.0 <= body["depletion_probability"] <= 1.0
    assert body["summary"]["corpus_at_retirement"] is not None


def test_same_seed_is_deterministic(client: TestClient) -> None:
    a = client.post("/simulate", json=VALID).json()
    b = client.post("/simulate", json=VALID).json()
    assert a["bands"] == b["bands"]


@pytest.mark.parametrize(
    "patch",
    [
        {"monthly_sip": -100},
        {"monthly_sip": 0},
        {"years_accumulate": 0},
        {"years_accumulate": 41},
        {"n_paths": 10**9},
        {"inflation_pct": -0.01},
        {"sip_stepup_pct": -0.1},
        {"annual_volatility": -0.1},
        {"goal_amount_inr": -5},
        {"withdrawal_phase": {"years_withdraw": 0, "monthly_withdrawal_today_rupees": 1}},
        {"withdrawal_phase": {"years_withdraw": 10, "monthly_withdrawal_today_rupees": -1}},
        {"unknown_field": 1},
    ],
)
def test_invalid_inputs_return_422(client: TestClient, patch: dict[str, Any]) -> None:
    assert client.post("/simulate", json={**VALID, **patch}).status_code == 422


def test_missing_required_returns_422(client: TestClient) -> None:
    assert client.post("/simulate", json={"monthly_sip": 1000}).status_code == 422


def test_historical_stats_fallback_when_yfinance_fails(client: TestClient) -> None:
    r = client.get("/historical-stats")
    assert r.status_code == 200
    body = r.json()
    assert body["is_fallback"] is True and body["source"] == "fallback"
    assert body["annual_return"] == FALLBACK_ANNUAL_RETURN
    assert body["annual_volatility"] == FALLBACK_ANNUAL_VOLATILITY
    assert body["message"]


def test_historical_stats_live_then_cache(
    client: TestClient, set_download: Callable[[Callable[..., pd.DataFrame]], None]
) -> None:
    set_download(lambda *a, **k: make_price_frame())
    first = client.get("/historical-stats").json()
    second = client.get("/historical-stats").json()
    assert first["source"] == "live" and second["source"] == "cache"
    assert first["n_observations"] > 100
    assert first["start_date"] and first["end_date"]


def test_cors_header_for_vite_origin(client: TestClient) -> None:
    r = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_simulate_10k_paths_40_years_under_2s(client: TestClient) -> None:
    import time

    start = time.perf_counter()
    r = client.post(
        "/simulate",
        json={
            **VALID,
            "years_accumulate": 40,
            "n_paths": 10_000,
            "annual_volatility": 0.18,
            "expected_annual_return": 0.12,
        },
    )
    assert r.status_code == 200
    assert time.perf_counter() - start < 2.0
