/**
 * In-browser port of backend/app/engine/simulate.py + metrics.py, so the app
 * runs with no server. Same model and equations (see README):
 *
 *   log_mean = ln(1 + r)/12 - sigma^2/24,  log_std = sigma/sqrt(12)
 *   g_t = exp(log_mean + log_std * Z)
 *   accumulation: b = (b + SIP_t) * g_t,  SIP_t = P (1 + stepup)^floor((t-1)/12)
 *   withdrawal:   b = max(b - W_t, 0) * g_t,  W_t = W_today (1 + infl)^floor((t-1)/12)
 *
 * Random numbers come from a JS PRNG, so a given seed gives different paths
 * than NumPy, but the same distribution.
 */
import type { PercentileKey, SimulateRequest, SimulateResponse, CorpusStats, HistoricalStats } from "../api";
import { NormalRng } from "./rng";

const MONTHS = 12;
const PCTS: [PercentileKey, number][] = [
  ["p5", 5], ["p10", 10], ["p25", 25], ["p50", 50], ["p75", 75], ["p90", 90], ["p95", 95],
];

/** Linear-interpolated percentile of a sorted array (NumPy's default method). */
function pctSorted(sorted: Float64Array, p: number): number {
  const pos = (p / 100) * (sorted.length - 1);
  const lo = Math.floor(pos);
  const hi = Math.min(lo + 1, sorted.length - 1);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

function stats(values: Float64Array, scale = 1): CorpusStats {
  const s = Float64Array.from(values).sort();
  let sum = 0;
  for (let i = 0; i < s.length; i++) sum += s[i];
  return {
    median: pctSorted(s, 50) / scale,
    mean: sum / s.length / scale,
    p5: pctSorted(s, 5) / scale,
    p95: pctSorted(s, 95) / scale,
  };
}

/** Mirrors the backend's Pydantic limits (app/config.py) since there is no server to validate. */
export function validate(req: SimulateRequest): void {
  const bad: string[] = [];
  const check = (ok: boolean, msg: string) => ok || bad.push(msg);
  check(req.monthly_sip > 0 && req.monthly_sip <= 1e8, "Monthly SIP must be between ₹1 and ₹10 Cr");
  check(req.sip_stepup_pct >= 0 && req.sip_stepup_pct <= 0.5, "Step-up must be 0–50%");
  check(Number.isInteger(req.years_accumulate) && req.years_accumulate >= 1 && req.years_accumulate <= 40, "Years investing must be 1–40");
  check(req.inflation_pct >= 0 && req.inflation_pct <= 0.3, "Inflation must be 0–30%");
  if (req.expected_annual_return != null) check(req.expected_annual_return >= -0.5 && req.expected_annual_return <= 1, "Return must be −50% to 100%");
  if (req.annual_volatility != null) check(req.annual_volatility >= 0 && req.annual_volatility <= 1.5, "Volatility must be 0–150%");
  if (req.goal_amount_inr != null) check(req.goal_amount_inr >= 0, "Goal can't be negative");
  if (req.withdrawal_phase) {
    const w = req.withdrawal_phase;
    check(Number.isInteger(w.years_withdraw) && w.years_withdraw >= 1 && w.years_withdraw <= 40, "Years withdrawing must be 1–40");
    check(w.monthly_withdrawal_today_rupees > 0, "Withdrawal must be positive");
  }
  check(Number.isInteger(req.n_paths) && req.n_paths >= 100 && req.n_paths <= 50_000, "Paths must be 100–50,000");
  if (bad.length) throw new Error(bad.join("; "));
}

export function simulateLocal(req: SimulateRequest, historical: HistoricalStats): SimulateResponse {
  validate(req);
  const started = performance.now();
  const r = req.expected_annual_return ?? historical.annual_return;
  const sigma = req.annual_volatility ?? historical.annual_volatility;
  const histSource = historical.is_fallback ? "fallback" : "historical";
  const n = req.n_paths;
  const accYears = req.years_accumulate;
  const wd = req.withdrawal_phase ?? null;
  const totalYears = accYears + (wd ? wd.years_withdraw : 0);
  const accMonths = accYears * MONTHS;
  const totalMonths = totalYears * MONTHS;
  const infl = req.inflation_pct;

  const logMean = Math.log1p(r) / MONTHS - (sigma * sigma) / (2 * MONTHS);
  const logStd = sigma / Math.sqrt(MONTHS);
  const rng = new NormalRng(req.seed);

  const balance = new Float64Array(n);
  const depletionMonth = new Int32Array(n).fill(-1);
  // yearly[y] holds every path's balance at the end of year y (y = 0 is today).
  const yearly: Float64Array[] = [new Float64Array(n)];
  let invested = 0;
  let scheduledWd = 0;

  for (let t = 0; t < totalMonths; t++) {
    const yearIdx = Math.floor(t / MONTHS);
    const sip = t < accMonths ? req.monthly_sip * Math.pow(1 + req.sip_stepup_pct, yearIdx) : 0;
    const w = t >= accMonths && wd ? wd.monthly_withdrawal_today_rupees * Math.pow(1 + infl, yearIdx) : 0;
    invested += sip;
    scheduledWd += w;
    const flow = sip - w;
    for (let i = 0; i < n; i++) {
      let b = balance[i] + flow;
      if (w > 0 && b <= 0) {
        if (depletionMonth[i] < 0) depletionMonth[i] = t + 1;
        b = 0;
      }
      balance[i] = b * Math.exp(logMean + logStd * rng.normal());
    }
    if ((t + 1) % MONTHS === 0) yearly.push(Float64Array.from(balance));
  }

  const deflate = (y: number) => Math.pow(1 + infl, y);
  const nominal = {} as Record<PercentileKey, number[]>;
  const real = {} as Record<PercentileKey, number[]>;
  for (const [k] of PCTS) {
    nominal[k] = [];
    real[k] = [];
  }
  yearly.forEach((vals, y) => {
    const s = Float64Array.from(vals).sort();
    for (const [k, p] of PCTS) {
      const v = pctSorted(s, p);
      nominal[k].push(v);
      real[k].push(v / deflate(y));
    }
  });

  const atGoal = yearly[accYears];
  const final = yearly[totalYears];
  let depleted = 0;
  const depMonths: number[] = [];
  for (let i = 0; i < n; i++) {
    if (depletionMonth[i] >= 0) {
      depleted++;
      depMonths.push(depletionMonth[i]);
    }
  }
  depMonths.sort((a, b) => a - b);
  const medianDep =
    depMonths.length === 0
      ? null
      : (depMonths.length % 2
          ? depMonths[(depMonths.length - 1) / 2]
          : (depMonths[depMonths.length / 2 - 1] + depMonths[depMonths.length / 2]) / 2) / MONTHS;

  let goalHits = 0;
  if (req.goal_amount_inr != null) for (let i = 0; i < n; i++) if (atGoal[i] >= req.goal_amount_inr) goalHits++;

  return {
    years: yearly.map((_, y) => y),
    accumulation_years: accYears,
    horizon_years: totalYears,
    bands: { nominal, real },
    summary: {
      total_invested: invested,
      final_corpus: { nominal: stats(final), real: stats(final, deflate(totalYears)) },
      corpus_at_retirement: wd ? { nominal: stats(atGoal), real: stats(atGoal, deflate(accYears)) } : null,
      total_withdrawal_scheduled: wd ? scheduledWd : null,
      median_depletion_year: wd ? medianDep : null,
    },
    goal_amount_inr: req.goal_amount_inr ?? null,
    goal_year: accYears,
    goal_success_probability: req.goal_amount_inr != null ? goalHits / n : null,
    depletion_probability: wd ? depleted / n : null,
    assumptions: {
      expected_annual_return: r,
      annual_volatility: sigma,
      return_source: req.expected_annual_return != null ? "override" : histSource,
      volatility_source: req.annual_volatility != null ? "override" : histSource,
      inflation_pct: infl,
      monthly_log_mean: logMean,
      monthly_log_std: logStd,
      n_paths: n,
      seed: req.seed,
      historical: req.expected_annual_return != null && req.annual_volatility != null ? null : historical,
    },
    elapsed_ms: performance.now() - started,
  };
}
