import type { SimulateResponse } from "../api";
import { formatINRShort, formatPct } from "../format";

interface CardProps {
  label: string;
  value: string;
  sub?: string;
  tone?: "good" | "warn" | "bad";
}

function Card({ label, value, sub, tone }: CardProps) {
  return (
    <div className={`card${tone ? ` card-${tone}` : ""}`}>
      <div className="card-label">{label}</div>
      <div className="card-value">{value}</div>
      {sub && <div className="card-sub">{sub}</div>}
    </div>
  );
}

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
        value={formatINRShort(s.total_invested)}
        sub={`over ${data.accumulation_years} years`}
      />
      <Card
        label={hasWd ? "Median corpus at end" : "Median final corpus"}
        value={formatINRShort(s.final_corpus.nominal.median)}
        sub={hasWd ? `after ${data.horizon_years} years` : `gain ${formatINRShort(gain)} over invested`}
      />
      <Card
        label="Median in today's ₹"
        value={formatINRShort(s.final_corpus.real.median)}
        sub={`at ${formatPct(data.assumptions.inflation_pct)} inflation`}
      />
      {hasWd && s.corpus_at_retirement && (
        <Card
          label="Median at retirement"
          value={formatINRShort(s.corpus_at_retirement.nominal.median)}
          sub={`${formatINRShort(s.corpus_at_retirement.real.median)} in today's ₹`}
        />
      )}
      {data.goal_success_probability !== null && (
        <Card
          label="Goal success"
          value={formatPct(data.goal_success_probability, 0)}
          sub={`reach ${formatINRShort(data.goal_amount_inr ?? 0)} by year ${data.goal_year}`}
          tone={toneForSuccess(data.goal_success_probability)}
        />
      )}
      {data.depletion_probability !== null && (
        <Card
          label="Runs out of money"
          value={formatPct(data.depletion_probability, 0)}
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
