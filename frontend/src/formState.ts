import type { SimulateRequest } from "./api";

/** Form values in UI units (percentages as whole numbers, e.g. 12 = 12%). */
export interface FormState {
  monthlySip: number;
  stepupPct: number;
  years: number;
  /** null = use the historical estimate */
  returnPct: number | null;
  volatilityPct: number | null;
  inflationPct: number;
  withdrawalEnabled: boolean;
  yearsWithdraw: number;
  monthlyWithdrawal: number;
  goalEnabled: boolean;
  goalAmount: number;
  nPaths: number;
  seed: number;
}

export const DEFAULT_FORM: FormState = {
  monthlySip: 10_000,
  stepupPct: 10,
  years: 20,
  returnPct: null,
  volatilityPct: null,
  inflationPct: 6,
  withdrawalEnabled: false,
  yearsWithdraw: 25,
  monthlyWithdrawal: 50_000,
  goalEnabled: true,
  goalAmount: 1e7,
  nPaths: 10_000,
  seed: 42,
};

export const LIMITS = {
  monthlySip: { min: 500, max: 500_000, step: 500 },
  stepupPct: { min: 0, max: 50, step: 1 },
  years: { min: 1, max: 40, step: 1 },
  returnPct: { min: -10, max: 30, step: 0.1 },
  volatilityPct: { min: 0, max: 60, step: 0.1 },
  inflationPct: { min: 0, max: 15, step: 0.1 },
  yearsWithdraw: { min: 1, max: 40, step: 1 },
  monthlyWithdrawal: { min: 1_000, max: 1_000_000, step: 1_000 },
  goalAmount: { min: 1e5, max: 5e8, step: 1e5 },
  nPaths: { min: 1_000, max: 50_000, step: 1_000 },
} as const;

export function toRequest(f: FormState): SimulateRequest {
  return {
    monthly_sip: f.monthlySip,
    sip_stepup_pct: f.stepupPct / 100,
    years_accumulate: f.years,
    expected_annual_return: f.returnPct === null ? null : f.returnPct / 100,
    annual_volatility: f.volatilityPct === null ? null : f.volatilityPct / 100,
    inflation_pct: f.inflationPct / 100,
    withdrawal_phase: f.withdrawalEnabled
      ? { years_withdraw: f.yearsWithdraw, monthly_withdrawal_today_rupees: f.monthlyWithdrawal }
      : null,
    goal_amount_inr: f.goalEnabled ? f.goalAmount : null,
    n_paths: f.nPaths,
    seed: f.seed,
  };
}
