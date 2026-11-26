import type { SimulateResponse } from "../api";
import { formatINRShort, formatPct } from "../format";
import { useCountUp } from "../useCountUp";

/** The headline: median corpus, counted up, with a gold meter for goal odds or survival odds. */
export function Hero({ data, real }: { data: SimulateResponse; real: boolean }) {
  const s = data.summary;
  const hasWd = s.corpus_at_retirement !== null;
  const headline = hasWd ? s.corpus_at_retirement! : s.final_corpus;
  const target = real ? headline.real.median : headline.nominal.median;
  const shown = useCountUp(target);
  const year = hasWd ? data.accumulation_years : data.horizon_years;

  const meter =
    data.depletion_probability !== null
      ? { label: `Money lasts all ${data.horizon_years - data.accumulation_years} years of withdrawals`, p: 1 - data.depletion_probability }
      : data.goal_success_probability !== null
        ? { label: `Chance of reaching ${formatINRShort(data.goal_amount_inr ?? 0)}`, p: data.goal_success_probability }
        : null;

  return (
    <section className="panel hero" aria-live="polite">
      <div className="eyebrow">{hasWd ? "Likely corpus at retirement" : "Likely corpus"} · year {year}</div>
      <div className="hero-number gilded">{formatINRShort(shown)}</div>
      <p className="hero-sub">
        The middle outcome of {data.assumptions.n_paths.toLocaleString("en-IN")} simulated markets
        {real ? ", in today's money" : ""}. You invest <strong>{formatINRShort(s.total_invested)}</strong>; one in
        twenty paths ends below <strong>{formatINRShort(real ? headline.real.p5 : headline.nominal.p5)}</strong> and one in
        twenty above <strong>{formatINRShort(real ? headline.real.p95 : headline.nominal.p95)}</strong>.
      </p>
      {meter && (
        <div className="hero-meter">
          <div className="meter-label">
            <span>{meter.label}</span>
            <b>{formatPct(meter.p, 0)}</b>
          </div>
          <div className="meter" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(meter.p * 100)} aria-label={meter.label}>
            <span style={{ width: `${Math.max(2, meter.p * 100)}%` }} />
          </div>
        </div>
      )}
    </section>
  );
}
