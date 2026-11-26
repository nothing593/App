import type { SimulateResponse } from "../api";
import type { PointerEvent } from "react";
import { formatINRShort, formatPct } from "../format";
import { useCountUp } from "../useCountUp";

interface CardProps {
  label: string;
  value: number;
  format: (v: number) => string;
  sub?: string;
  tone?: "good" | "warn" | "bad";
}

function glow(e: PointerEvent<HTMLDivElement>) {
  const r = e.currentTarget.getBoundingClientRect();
  e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
  e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
}

function Card({ label, value, format, sub, tone }: CardProps) {
  const shown = useCountUp(value);
  return (
    <div className={`card${tone ? ` card-${tone}` : ""}`} onPointerMove={glow}>
      <div className="card-label">{label}</div>
      <div className="card-value">{format(shown)}</div>
      {sub && <div className="card-sub">{sub}</div>}
    </div>
  );
}

const inr = (v: number) => formatINRShort(v);
const pct = (v: number) => formatPct(v, 0);

function toneForSuccess(p: number): CardProps["tone"] {
  return p >= 0.8 ? "good" : p >= 0.5 ? "warn" : "bad";
}

export function SummaryCards({ data }: { data: SimulateResponse }) {
  const s = data.summary;
  const gain = s.final_corpus.nominal.median - s.total_invested;
  const hasWd = data.depletion_probability !== null;
  return (
    <div className="cards">
      <Card
        label="Total invested"
        value={s.total_invested} format={inr}
        sub={`over ${data.accumulation_years} years`}
      />
      <Card
        label={hasWd ? "Median corpus at end" : "Median final corpus"}
        value={s.final_corpus.nominal.median} format={inr}
        sub={hasWd ? `after ${data.horizon_years} years` : `gain ${formatINRShort(gain)} over invested`}
      />
      <Card
        label="Median in today's ₹"
        value={s.final_corpus.real.median} format={inr}
        sub={`at ${formatPct(data.assumptions.inflation_pct)} inflation`}
      />
      {hasWd && s.corpus_at_retirement && (
        <Card
          label="Median at retirement"
          value={s.corpus_at_retirement.nominal.median} format={inr}
          sub={`${formatINRShort(s.corpus_at_retirement.real.median)} in today's ₹`}
        />
      )}
      {data.goal_success_probability !== null && (
        <Card
          label="Goal success"
          value={data.goal_success_probability} format={pct}
          sub={`reach ${formatINRShort(data.goal_amount_inr ?? 0)} by year ${data.goal_year}`}
          tone={toneForSuccess(data.goal_success_probability)}
        />
      )}
      {data.depletion_probability !== null && (
        <Card
          label="Runs out of money"
          value={data.depletion_probability} format={pct}
          sub={
            s.median_depletion_year !== null
              ? `median year ${s.median_depletion_year.toFixed(1)} when it does`
              : "no path depleted"
          }
          tone={data.depletion_probability <= 0.1 ? "good" : data.depletion_probability <= 0.3 ? "warn" : "bad"}
        />
      )}
    </div>
  );
}
