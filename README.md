# SIP Monte Carlo Simulator

A web app for Indian investors that simulates 10,000 possible market paths for a
monthly SIP (systematic investment plan) and shows the spread of outcomes, not
just one number. Enter your SIP, yearly step-up, horizon, inflation, an optional
goal and an optional retirement withdrawal phase. Return and volatility default
to estimates from 10 years of Nifty 50 history, and you can override them.

![Fan chart](docs/screenshot-desktop.png)

*With a withdrawal phase, in today's rupees:*

![Withdrawal phase](docs/screenshot-withdrawal.png)

Everything is free and open source: FastAPI, NumPy, pandas, React, Recharts, and
Yahoo Finance data through `yfinance`. No API keys or paid services.

## Methodology

### In plain English

Each simulated month, the market moves by a random amount drawn from a bell
curve on the log scale (a log-normal model). The centre and width of that curve
come from the expected annual return and volatility. Your SIP is added at the
end of every month and grows with that month's return. SIPs step up once a year.
If you add a withdrawal phase, contributions stop and a monthly withdrawal
(stated in today's money, rising with inflation every year) is taken out instead.
If a path runs out of money it stays at zero. Repeating this 10,000 times gives
a distribution; we report percentiles, the chance of hitting your goal, and the
chance of running out.

### Equations

Monthly log-return parameters from annual return `r` and volatility `σ`:

```
μ_m = ln(1 + r)/12 − σ²/24
σ_m = σ / √12
g_t = exp(μ_m + σ_m · Z_t),   Z_t ~ N(0, 1)
```

The `−σ²/24` term makes the expected (arithmetic) annual growth equal `r`. The
median path grows more slowly, at about `(1 + r)·e^(−σ²/2)` a year (volatility drag).

Accumulation, months `t = 1 … 12·Y`:

```
SIP_t     = P · (1 + step_up)^⌊(t−1)/12⌋
balance_t = (balance_{t−1} + SIP_t) · g_t
```

Withdrawal, months after accumulation:

```
W_t       = W_today · (1 + inflation)^⌊(t−1)/12⌋
balance_t = max(balance_{t−1} − W_t, 0) · g_t
```

Real (today's money) values: `real_t = nominal_t / (1 + inflation)^(t/12)`.

Outputs: percentile bands (5, 10, 25, 50, 75, 90, 95) at every year end, final
corpus median/mean/5th/95th (nominal and real), goal success probability (share
of paths at or above the goal at the end of accumulation), depletion probability
(share of paths that hit zero), and total amount invested.

### Historical assumptions

`backend/app/data/historical.py` downloads `^NSEI` daily closes for the last 10
years, takes the last close of each month, computes monthly log returns and
annualises:

```
σ_annual = std(monthly log returns) · √12
r_annual = mean(monthly log returns) · 12 + σ_annual²/2
```

The result is cached on disk for 24 hours. If the download fails, the app uses
a stale cache if one exists, otherwise a documented default of **r = 12%,
σ = 18%**, and says so in the response (`is_fallback`, `message`) and in the UI.

**`yfinance` is an unofficial source** that scrapes Yahoo Finance and can break
or be rate limited. **Past returns do not predict future returns.** `^NSEI` is a
price index, so dividends are not included.

## Limitations

- Normal log returns understate fat tails: real markets crash more often than a
  bell curve suggests.
- Historical returns are not a forecast. Ten years is a short and specific window.
- No taxes (LTCG/STCG), no expense ratio, exit loads or other fees.
- No regime changes, crashes or volatility clustering; months are independent.
- A single index (Nifty 50). No debt, gold or international allocation, and no
  rebalancing.
- Inflation is a constant, not random.

## Run locally

Requirements: Python 3.11+, Node 20+.

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

API docs at http://localhost:8000/docs.

### Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Set `VITE_API_URL` if the backend is not on `http://localhost:8000`.

### Docker Compose

```bash
docker compose up --build
```

Frontend on http://localhost:5173, backend on http://localhost:8000.

## Tests and checks

```bash
cd backend
pytest              # all tests mock yfinance; no network needed
ruff check . && ruff format --check .
mypy app tests      # strict mode

cd ../frontend
npm run typecheck   # tsc
```

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/simulate` | Run the simulation |
| `GET` | `/historical-stats` | Nifty 50 estimate, dates, observation count, source (`live`/`cache`/`fallback`) |
| `GET` | `/health` | Liveness |

Example request:

```json
{
  "monthly_sip": 10000,
  "sip_stepup_pct": 0.10,
  "years_accumulate": 20,
  "inflation_pct": 0.06,
  "goal_amount_inr": 10000000,
  "n_paths": 10000,
  "seed": 42
}
```

Leave out `expected_annual_return` / `annual_volatility` to use the historical
estimate. Add `"withdrawal_phase": {"years_withdraw": 30, "monthly_withdrawal_today_rupees": 50000}`
for retirement.

## Example results

Run with the fallback assumptions (r = 12%, σ = 18%), 10,000 paths, seed 42.

**Scenario A:** ₹10,000/month, 10% yearly step-up, 20 years, 6% inflation, goal ₹1 Cr.

| | Nominal | Today's ₹ |
|---|---|---|
| Total invested | ₹68.73 L | |
| Median final corpus | ₹1.63 Cr | ₹50.98 L |
| Mean final corpus | ₹1.87 Cr | ₹58.26 L |
| 5th percentile | ₹80.0 L | ₹24.9 L |
| 95th percentile | ₹3.71 Cr | ₹1.16 Cr |
| Goal success (≥ ₹1 Cr at year 20) | 86.3% | |

Year-end percentiles (nominal):

| Year | 10th | Median | 90th |
|---|---|---|---|
| 5 | ₹7.01 L | ₹9.40 L | ₹12.76 L |
| 10 | ₹20.40 L | ₹30.65 L | ₹47.71 L |
| 15 | ₹45.36 L | ₹74.51 L | ₹1.30 Cr |
| 20 | ₹92.45 L | ₹1.63 Cr | ₹3.08 Cr |

Sanity check: with zero volatility the same inputs give ₹1.86 Cr, which matches
the Monte Carlo *mean* (₹1.87 Cr). The median is lower because of volatility drag.

**Scenario B:** ₹25,000/month, 5% step-up, 25 years, then withdraw ₹50,000/month
in today's money (₹2.15 L/month nominal at retirement, rising 6% a year) for 30
years, goal ₹5 Cr at retirement.

| | Value |
|---|---|
| Total invested | ₹1.43 Cr |
| Median corpus at retirement | ₹5.00 Cr nominal, ₹1.17 Cr today's ₹ |
| Goal success (≥ ₹5 Cr at year 25) | 50.0% |
| Depletion probability (runs out within 30 years) | 46.5% |
| Median year of depletion, among paths that ran out | 40.6 |

10,000 paths × 40 years runs in about 0.1–0.2 s.

## Project layout

```
backend/app/engine/simulate.py   Monte Carlo engine (pure NumPy)
backend/app/engine/metrics.py    percentiles, goal and depletion probability
backend/app/data/historical.py   yfinance fetch, cache, μ/σ estimation
backend/app/service.py           request → engine → response
backend/app/main.py              FastAPI routes
backend/app/config.py            all defaults and limits
frontend/src/                    React + Vite + Recharts UI
DECISIONS.md                     how spec ambiguities were resolved
```

## Possible extensions

- Tax modelling: LTCG/STCG on redemptions, the ₹1.25 L LTCG exemption, and
  post-tax withdrawals.
- Regime-switching or GARCH volatility, or bootstrapped historical returns, to
  capture crashes and fat tails.
- Multi-asset portfolios (equity, debt, gold) with correlations and rebalancing,
  plus glide paths that de-risk near retirement.
- Expense ratios, stochastic inflation, and lump-sum top-ups.

## Licence

MIT.
