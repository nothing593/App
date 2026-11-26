# Decisions

Ambiguities in the spec and how they were resolved. Each choice is the one that
seemed most reasonable; all are easy to change.

1. **Percent fields are decimals.** `sip_stepup_pct`, `inflation_pct`,
   `expected_annual_return` and `annual_volatility` are all decimals
   (`0.10` = 10%), matching the spec's `inflation_pct` default of `0.06`. The UI
   shows whole percentages and converts.

2. **Contribution timing and the closed form.** The spec says contributions occur
   at month end but gives the recurrence `balance_t = (balance_{t-1} + SIP_t) * g_t`,
   which lets each SIP earn that month's growth. I followed the recurrence. Its
   closed form with `sigma = 0` is therefore the annuity-due
   `P((1+i)^n - 1)/i * (1+i)`, not the ordinary annuity. `test_simulate.py`
   checks both the annuity-due closed form and a loop-based reference, as the
   spec suggests.

3. **Withdrawal inflation index counts from today.** The withdrawal is given in
   today's rupees, so `W_t = W_today * (1 + inflation)^(year_index)` uses whole
   years elapsed since today (so at retirement after 25 years the first withdrawal
   is already `W_today * 1.06^25`). Indexing from retirement would silently
   shrink the real withdrawal.

4. **Withdrawal order and depletion.** Each withdrawal month:
   `balance = max(balance - W_t, 0) * g_t`. A path is "depleted" if the balance
   is `<= 0` after any withdrawal, including the last month of the horizon. Once
   depleted it stays at 0. No SIPs are paid during the withdrawal phase.

5. **Goal is nominal and evaluated at the end of accumulation.** With or without
   a withdrawal phase, the goal is compared with the nominal balance at the end
   of the accumulation years (without a withdrawal phase that is also the end of
   the horizon). In the "Today's ₹" chart view the goal line is shown deflated
   to today's rupees so it stays comparable.

6. **Fan chart starts at year 0.** Percentile arrays have `total_years + 1`
   entries; index 0 is today (balance 0), index `k` is the end of year `k`.

7. **API null vs 0.** `goal_success_probability` is `null` when no goal is set
   and `depletion_probability` is `null` when there is no withdrawal phase. The
   engine-level `depletion_probability()` returns `0.0` for no withdrawal phase
   as the spec's test requires.

8. **Assumption source has three values.** `historical`, `fallback` (historical
   was requested but the download failed and the 12%/18% defaults were used) and
   `override`. Return and volatility can be overridden independently. The UI
   badge reads "Using historical", "Using historical (fallback)" or "Overridden".

9. **Stale cache beats the hard-coded fallback.** Order of preference: cache
   younger than 24h, live download, older cache (flagged `stale: true` with a
   message), then the documented 12%/18% fallback (flagged `is_fallback: true`).
   After a failed download the service waits 15 minutes before trying again so
   that offline use does not add a network timeout to every request.

10. **Estimation details.** Price series is `Close` (not adjusted; ^NSEI is a
    price index, so dividends are excluded, which understates total return by
    roughly 1–1.5% a year). Month-end is the last trading day of each calendar
    month. Standard deviation uses `ddof=1`. At least 24 monthly returns are
    required or the estimate is treated as a failure.

11. **Validation limits.** SIP 0 < x ≤ ₹10 Cr/month; step-up 0–50%; inflation
    0–30%; return −50%..+100%; volatility 0–150%; n_paths 100–50,000; seed
    0..2^32−1; unknown fields are rejected (422).

12. **Memory.** The growth-factor matrix `(n_paths, months)` is overwritten in
    place with balances, so peak memory is one float64 matrix: about 77 MB for
    10,000 paths × 80 years and 384 MB for the 50,000-path maximum.

13. **Extra outputs.** Beyond the spec: corpus at retirement, scheduled total
    withdrawal, median depletion year among depleted paths, monthly log
    parameters and `elapsed_ms`. A small `/simulate` service module
    (`app/service.py`) holds the glue so `main.py` only does routing.

14. **Frontend serving in Docker.** The frontend image builds the bundle and
    serves it with `vite preview` on port 5173, which is the CORS-allowed origin.
    The browser calls the API at `http://localhost:8000`.
