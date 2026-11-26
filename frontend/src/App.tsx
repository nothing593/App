import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchHistoricalStats, simulate, type HistoricalStats, type SimulateResponse } from "./api";
import { FanChart } from "./components/FanChart";
import { InputForm } from "./components/InputForm";
import { SummaryCards } from "./components/SummaryCards";
import { YearTable } from "./components/YearTable";
import { formatPct } from "./format";
import { DEFAULT_FORM, toRequest, type FormState } from "./formState";
import { useDebounce } from "./useDebounce";

const DEBOUNCE_MS = 400;

export default function App() {
  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const [historical, setHistorical] = useState<HistoricalStats | null>(null);
  const [historicalError, setHistoricalError] = useState<string | null>(null);
  const [result, setResult] = useState<SimulateResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [real, setReal] = useState(false);

  const onChange = useCallback((patch: Partial<FormState>) => setForm((f) => ({ ...f, ...patch })), []);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchHistoricalStats(ctrl.signal)
      .then(setHistorical)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setHistoricalError(e instanceof Error ? e.message : String(e));
      });
    return () => ctrl.abort();
  }, []);

  const request = useMemo(() => toRequest(form), [form]);
  const debounced = useDebounce(request, DEBOUNCE_MS);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    simulate(debounced, ctrl.signal)
      .then((r) => {
        setResult(r);
        setError(null);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [debounced]);

  return (
    <div className="app">
      <header className="app-header">
        <h1>SIP Monte Carlo Simulator</h1>
        <p>
          {form.nPaths.toLocaleString("en-IN")} simulated market paths for your monthly SIP. Assumptions default
          to Nifty 50 history. Not investment advice.
        </p>
      </header>
      <div className="layout">
        <aside>
          <InputForm value={form} onChange={onChange} historical={historical} historicalError={historicalError} />
        </aside>
        <main className="results" aria-busy={loading}>
          {error && (
            <div className="banner banner-error" role="alert">
              Simulation failed: {error}
            </div>
          )}
          {!result && !error && <div className="panel skeleton">Running simulation…</div>}
          {result && (
            <div className={loading ? "stale" : undefined}>
              <SummaryCards data={result} />
              <section className="panel">
                <div className="panel-head">
                  <div>
                    <h2>Range of outcomes</h2>
                    <p className="hint">
                      Return {formatPct(result.assumptions.expected_annual_return)} ({result.assumptions.return_source}),
                      volatility {formatPct(result.assumptions.annual_volatility)} ({result.assumptions.volatility_source})
                      {loading && <span className="spinner" aria-label="Updating" />}
                    </p>
                  </div>
                  <div className="segmented" role="group" aria-label="Value basis">
                    <button type="button" aria-pressed={!real} onClick={() => setReal(false)}>
                      Nominal
                    </button>
                    <button type="button" aria-pressed={real} onClick={() => setReal(true)}>
                      Today's ₹
                    </button>
                  </div>
                </div>
                <FanChart data={result} real={real} />
              </section>
              <section className="panel">
                <YearTable data={result} real={real} />
              </section>
            </div>
          )}
        </main>
      </div>
      <footer className="app-footer">
        Educational tool. Data from Yahoo Finance via yfinance (unofficial). Past returns do not predict future
        returns. No taxes or fees modelled.
      </footer>
    </div>
  );
}
