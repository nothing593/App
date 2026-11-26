"""FastAPI application: routing only. Logic lives in ``service`` and ``engine``."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import CORS_ORIGINS
from app.data.historical import HistoricalDataService
from app.schemas import HealthResponse, HistoricalStatsResponse, SimulateRequest, SimulateResponse
from app.service import historical_to_response, run_simulation

logging.basicConfig(level=logging.INFO)


def get_historical(request: Request) -> HistoricalDataService:
    """Dependency returning the app-wide historical data service."""
    svc: HistoricalDataService = request.app.state.historical
    return svc


Historical = Annotated[HistoricalDataService, Depends(get_historical)]


def create_app(historical: HistoricalDataService | None = None) -> FastAPI:
    """Build the app. Pass a custom ``HistoricalDataService`` for testing."""
    app = FastAPI(
        title="SIP Monte Carlo Simulator",
        version=__version__,
        description="Monte Carlo simulation of SIP outcomes for Indian investors.",
    )
    app.state.historical = historical or HistoricalDataService()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(CORS_ORIGINS),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    @app.get("/historical-stats", response_model=HistoricalStatsResponse)
    def historical_stats(svc: Historical) -> HistoricalStatsResponse:
        # Sync def: FastAPI runs it in a threadpool, so a slow download
        # does not block the event loop.
        return historical_to_response(svc.get_stats())

    @app.post("/simulate", response_model=SimulateResponse)
    def simulate_route(req: SimulateRequest, svc: Historical) -> SimulateResponse:
        return run_simulation(req, svc)

    return app


app = create_app()
