/** Typed client for the FastAPI backend. Rates are decimals, amounts are INR. */

import { simulateLocal } from "./engine/simulate";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/**
 * Standalone (app) mode: build with VITE_API_URL="" and the simulation runs in
 * the browser (a Web Worker), so no Python server is needed.
 */
export const STANDALONE: boolean = API_URL === "";

/** Assumptions used when there is no backend to fetch Nifty 50 history. */
export const BUILT_IN_STATS: HistoricalStats = {
  ticker: "^NSEI",
  annual_return: 0.12,
  annual_volatility: 0.18,
  start_date: null,
  end_date: null,
  n_observations: 0,
  source: "fallback",
  fetched_at: "",
  is_fallback: true,
  stale: false,
  message:
    "App mode uses built-in long-run assumptions for the Nifty 50 (return 12%, volatility 18%). Adjust them to your own view.",
};

export type PercentileKey = "p5" | "p10" | "p25" | "p50" | "p75" | "p90" | "p95";
export type AssumptionSource = "historical" | "fallback" | "override";

export interface WithdrawalPhase {
  years_withdraw: number;
  monthly_withdrawal_today_rupees: number;
}

export interface SimulateRequest {
  monthly_sip: number;
  sip_stepup_pct: number;
  years_accumulate: number;
  expected_annual_return?: number | null;
  annual_volatility?: number | null;
  inflation_pct: number;
  withdrawal_phase?: WithdrawalPhase | null;
  goal_amount_inr?: number | null;
  n_paths: number;
  seed: number;
}

export interface HistoricalStats {
  ticker: string;
  annual_return: number;
  annual_volatility: number;
  start_date: string | null;
  end_date: string | null;
  n_observations: number;
  source: "live" | "cache" | "fallback";
  fetched_at: string;
  is_fallback: boolean;
  stale: boolean;
  message: string | null;
}

export interface CorpusStats {
  median: number;
  mean: number;
  p5: number;
  p95: number;
}

export interface CorpusSummary {
  nominal: CorpusStats;
  real: CorpusStats;
}

export interface SimulateResponse {
  years: number[];
  accumulation_years: number;
  horizon_years: number;
  bands: {
    nominal: Record<PercentileKey, number[]>;
    real: Record<PercentileKey, number[]>;
  };
  summary: {
    total_invested: number;
    final_corpus: CorpusSummary;
    corpus_at_retirement: CorpusSummary | null;
    total_withdrawal_scheduled: number | null;
    median_depletion_year: number | null;
  };
  goal_amount_inr: number | null;
  goal_year: number;
  goal_success_probability: number | null;
  depletion_probability: number | null;
  assumptions: {
    expected_annual_return: number;
    annual_volatility: number;
    return_source: AssumptionSource;
    volatility_source: AssumptionSource;
    inflation_pct: number;
    monthly_log_mean: number;
    monthly_log_std: number;
    n_paths: number;
    seed: number;
    historical: HistoricalStats | null;
  };
  elapsed_ms: number;
}

export class ApiError extends Error {}

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object" && "detail" in body) {
        const d = (body as { detail: unknown }).detail;
        detail = Array.isArray(d)
          ? d
              .map((e: { loc?: unknown[]; msg?: string }) =>
                `${(e.loc ?? []).slice(1).join(".")}: ${e.msg ?? ""}`,
              )
              .join("; ")
          : String(d);
      }
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(detail);
  }
  return (await res.json()) as T;
}

export async function fetchHistoricalStats(signal?: AbortSignal): Promise<HistoricalStats> {
  if (STANDALONE) return BUILT_IN_STATS;
  return parse<HistoricalStats>(await fetch(`${API_URL}/historical-stats`, { signal }));
}

export async function simulate(
  req: SimulateRequest,
  signal?: AbortSignal,
): Promise<SimulateResponse> {
  if (STANDALONE) return simulateInWorker(req, signal);
  const res = await fetch(`${API_URL}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  return parse<SimulateResponse>(res);
}

let worker: Worker | null = null;
let nextId = 0;
let workerFailed = false;

function simulateInWorker(req: SimulateRequest, signal?: AbortSignal): Promise<SimulateResponse> {
  const runInline = () =>
    new Promise<SimulateResponse>((resolve, reject) => {
      try {
        resolve(simulateLocal(req, BUILT_IN_STATS));
      } catch (e) {
        reject(new ApiError(e instanceof Error ? e.message : String(e)));
      }
    });
  if (typeof Worker === "undefined" || workerFailed) return runInline();
  try {
    worker ??= new Worker(new URL("./engine/worker.ts", import.meta.url), { type: "module" });
  } catch {
    workerFailed = true; // e.g. sandboxed iframe: fall back to the main thread
    return runInline();
  }
  const w = worker;
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    const onMessage = (e: MessageEvent<{ id: number; result?: SimulateResponse; error?: string }>) => {
      if (e.data.id !== id) return;
      w.removeEventListener("message", onMessage);
      if (e.data.error !== undefined) reject(new ApiError(e.data.error));
      else resolve(e.data.result as SimulateResponse);
    };
    w.addEventListener("message", onMessage);
    w.addEventListener(
      "error",
      () => {
        workerFailed = true;
        w.removeEventListener("message", onMessage);
        runInline().then(resolve, reject);
      },
      { once: true },
    );
    signal?.addEventListener("abort", () => {
      w.removeEventListener("message", onMessage);
      reject(new DOMException("aborted", "AbortError"));
    });
    w.postMessage({ id, req, historical: BUILT_IN_STATS });
  });
}
