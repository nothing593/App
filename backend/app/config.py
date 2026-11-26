"""Single source of truth for defaults, limits and constants.

Every tunable number used by the engine, data layer and API lives here so
there are no magic numbers scattered through the code base.
"""

from __future__ import annotations

from pathlib import Path

# --- Calendar -------------------------------------------------------------
MONTHS_PER_YEAR: int = 12

# --- Simulation defaults ---------------------------------------------------
DEFAULT_N_PATHS: int = 10_000
MAX_N_PATHS: int = 50_000
MIN_N_PATHS: int = 100
DEFAULT_SEED: int = 42

DEFAULT_MONTHLY_SIP_INR: float = 10_000.0
DEFAULT_SIP_STEPUP: float = 0.0  # decimal, e.g. 0.10 = 10% a year
MAX_SIP_STEPUP: float = 0.50
DEFAULT_YEARS_ACCUMULATE: int = 20
MIN_YEARS: int = 1
MAX_YEARS: int = 40
DEFAULT_INFLATION: float = 0.06
MAX_INFLATION: float = 0.30

# Bounds for user-overridden return assumptions (decimals).
MIN_ANNUAL_RETURN: float = -0.50
MAX_ANNUAL_RETURN: float = 1.00
MAX_ANNUAL_VOLATILITY: float = 1.50

# Percentiles reported for the fan chart and table.
PERCENTILES: tuple[int, ...] = (5, 10, 25, 50, 75, 90, 95)

# --- Historical data -------------------------------------------------------
NIFTY_TICKER: str = "^NSEI"
HISTORY_YEARS: int = 10
CACHE_MAX_AGE_HOURS: float = 24.0
CACHE_DIR: Path = Path(__file__).resolve().parent.parent / ".cache"
CACHE_FILE: Path = CACHE_DIR / "nifty_stats.json"
# Minimum monthly observations required to trust an estimate.
MIN_MONTHLY_OBSERVATIONS: int = 24

# Documented fallback used when the download fails.
FALLBACK_ANNUAL_RETURN: float = 0.12
FALLBACK_ANNUAL_VOLATILITY: float = 0.18

# --- API -------------------------------------------------------------------
CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)

# How long yfinance may take before we give up and use the fallback.
DOWNLOAD_TIMEOUT_SECONDS: float = 15.0
# After a failed download, wait this long before trying the network again
# (avoids every /simulate call paying the timeout while offline).
FAILED_FETCH_RETRY_MINUTES: float = 15.0

# --- Request validation limits ---------------------------------------------
MAX_MONTHLY_SIP_INR: float = 1e8  # 10 crore a month
MAX_MONTHLY_WITHDRAWAL_INR: float = 1e8
MAX_GOAL_INR: float = 1e13
