/** Typed client for the FastAPI backend. Rates are decimals, amounts are INR. */

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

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
  return parse<HistoricalStats>(await fetch(`${API_URL}/historical-stats`, { signal }));
}

export async function simulate(
  req: SimulateRequest,
  signal?: AbortSignal,
): Promise<SimulateResponse> {
  const res = await fetch(`${API_URL}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  return parse<SimulateResponse>(res);
}
