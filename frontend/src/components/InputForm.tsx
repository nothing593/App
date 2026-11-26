import type { HistoricalStats } from "../api";
import { formatINRShort } from "../format";
import { LIMITS, type FormState } from "../formState";

interface Props {
  value: FormState;
  onChange: (patch: Partial<FormState>) => void;
  historical: HistoricalStats | null;
  historicalError: string | null;
}

interface FieldProps {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  suffix?: string;
  hint?: string;
  badge?: React.ReactNode;
  onChange: (v: number) => void;
}

function Field({ id, label, value, min, max, step, suffix, hint, badge, onChange }: FieldProps) {
  const handle = (raw: string) => {
    const v = Number(raw);
    if (raw !== "" && Number.isFinite(v)) onChange(v);
  };
  return (
    <div className="field">
      <div className="field-head">
        <label htmlFor={id}>{label}</label>
        {badge}
      </div>
      <div className="field-inputs">
        <input
          type="range"
          aria-label={`${label} slider`}
          min={min}
          max={max}
          step={step}
          value={Math.min(Math.max(value, min), max)}
          style={{ "--fill": `${((Math.min(Math.max(value, min), max) - min) / (max - min)) * 100}%` } as React.CSSProperties}
          onChange={(e) => handle(e.target.value)}
        />
        <div className="number-wrap">
          <input
            id={id}
            type="number"
            min={min}
            max={max}
            step={step}
            value={value}
            onChange={(e) => handle(e.target.value)}
          />
          {suffix && <span className="suffix">{suffix}</span>}
        </div>
      </div>
      {hint && <div className="hint">{hint}</div>}
    </div>
  );
}

function Toggle(props: { id: string; label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="toggle" htmlFor={props.id}>
      <input
        id={props.id}
        type="checkbox"
        checked={props.checked}
        onChange={(e) => props.onChange(e.target.checked)}
      />
      <span className="toggle-track" aria-hidden="true" />
      {props.label}
    </label>
  );
}

function SourceBadge(props: { overridden: boolean; fallback: boolean; onReset: () => void }) {
  if (props.overridden) {
    return (
      <span className="badge badge-override">
        Overridden
        <button type="button" className="badge-reset" onClick={props.onReset} title="Use historical">
          reset
        </button>
      </span>
    );
  }
  return (
    <span className={`badge ${props.fallback ? "badge-fallback" : "badge-historical"}`}>
      {props.fallback ? "Using historical (fallback)" : "Using historical"}
    </span>
  );
}

export function InputForm({ value, onChange, historical, historicalError }: Props) {
  const histReturn = historical ? historical.annual_return * 100 : null;
  const histVol = historical ? historical.annual_volatility * 100 : null;
  const fallback = historical?.is_fallback ?? false;

  return (
    <form className="panel form" onSubmit={(e) => e.preventDefault()} aria-label="Simulation inputs">
      <h2>Your SIP</h2>
      <Field
        id="sip"
        label="Monthly SIP"
        {...LIMITS.monthlySip}
        value={value.monthlySip}
        suffix="₹"
        hint={formatINRShort(value.monthlySip)}
        onChange={(v) => onChange({ monthlySip: v })}
      />
      <Field
        id="stepup"
        label="Annual step-up"
        {...LIMITS.stepupPct}
        value={value.stepupPct}
        suffix="%"
        onChange={(v) => onChange({ stepupPct: v })}
      />
      <Field
        id="years"
        label="Years investing"
        {...LIMITS.years}
        value={value.years}
        suffix="yrs"
        onChange={(v) => onChange({ years: v })}
      />

      <h2>Market assumptions</h2>
      <Field
        id="return"
        label="Expected return (p.a.)"
        {...LIMITS.returnPct}
        value={value.returnPct ?? Number((histReturn ?? 12).toFixed(2))}
        suffix="%"
        badge={
          <SourceBadge
            overridden={value.returnPct !== null}
            fallback={fallback}
            onReset={() => onChange({ returnPct: null })}
          />
        }
        onChange={(v) => onChange({ returnPct: v })}
      />
      <Field
        id="vol"
        label="Volatility (p.a.)"
        {...LIMITS.volatilityPct}
        value={value.volatilityPct ?? Number((histVol ?? 18).toFixed(2))}
        suffix="%"
        badge={
          <SourceBadge
            overridden={value.volatilityPct !== null}
            fallback={fallback}
            onReset={() => onChange({ volatilityPct: null })}
          />
        }
        onChange={(v) => onChange({ volatilityPct: v })}
      />
      {historical && (
        <p className="hint source-note">
          {historical.is_fallback
            ? historical.message
            : `Nifty 50, ${historical.start_date} to ${historical.end_date}, ${historical.n_observations} monthly returns (${historical.source}${historical.stale ? ", stale" : ""}).`}
        </p>
      )}
      {historicalError && <p className="hint error-text">Could not load historical stats: {historicalError}</p>}
      <Field
        id="inflation"
        label="Inflation (p.a.)"
        {...LIMITS.inflationPct}
        value={value.inflationPct}
        suffix="%"
        onChange={(v) => onChange({ inflationPct: v })}
      />

      <h2>Goal and retirement</h2>
      <Toggle
        id="goal-toggle"
        label="Set a target corpus"
        checked={value.goalEnabled}
        onChange={(v) => onChange({ goalEnabled: v })}
      />
      {value.goalEnabled && (
        <Field
          id="goal"
          label="Target corpus (nominal)"
          {...LIMITS.goalAmount}
          value={value.goalAmount}
          suffix="₹"
          hint={`${formatINRShort(value.goalAmount)} at the end of year ${value.years}`}
          onChange={(v) => onChange({ goalAmount: v })}
        />
      )}
      <Toggle
        id="wd-toggle"
        label="Add a withdrawal phase"
        checked={value.withdrawalEnabled}
        onChange={(v) => onChange({ withdrawalEnabled: v })}
      />
      {value.withdrawalEnabled && (
        <>
          <Field
            id="wd-years"
            label="Years withdrawing"
            {...LIMITS.yearsWithdraw}
            value={value.yearsWithdraw}
            suffix="yrs"
            onChange={(v) => onChange({ yearsWithdraw: v })}
          />
          <Field
            id="wd-amount"
            label="Monthly withdrawal (today's ₹)"
            {...LIMITS.monthlyWithdrawal}
            value={value.monthlyWithdrawal}
            suffix="₹"
            hint={`${formatINRShort(value.monthlyWithdrawal)} today, rising with inflation`}
            onChange={(v) => onChange({ monthlyWithdrawal: v })}
          />
        </>
      )}

      <details className="advanced">
        <summary>Simulation settings</summary>
        <Field
          id="paths"
          label="Number of paths"
          {...LIMITS.nPaths}
          value={value.nPaths}
          onChange={(v) => onChange({ nPaths: Math.round(v) })}
        />
        <Field
          id="seed"
          label="Random seed"
          min={0}
          max={9999}
          step={1}
          value={value.seed}
          onChange={(v) => onChange({ seed: Math.max(0, Math.round(v)) })}
        />
      </details>
    </form>
  );
}
