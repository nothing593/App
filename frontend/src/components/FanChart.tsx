import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from "recharts";
import type { PercentileKey, SimulateResponse } from "../api";
import { formatAxis, formatINRShort } from "../format";

interface Props {
  data: SimulateResponse;
  real: boolean;
}

interface Row {
  year: number;
  outer: [number, number];
  mid: [number, number];
  inner: [number, number];
  p50: number;
  values: Record<PercentileKey, number>;
}

const KEYS: PercentileKey[] = ["p5", "p10", "p25", "p50", "p75", "p90", "p95"];

function buildRows(data: SimulateResponse, real: boolean): Row[] {
  const b = real ? data.bands.real : data.bands.nominal;
  return data.years.map((year, i) => {
    const values = Object.fromEntries(KEYS.map((k) => [k, b[k][i]])) as Record<PercentileKey, number>;
    return {
      year,
      outer: [values.p5, values.p95],
      mid: [values.p10, values.p90],
      inner: [values.p25, values.p75],
      p50: values.p50,
      values,
    };
  });
}

function FanTooltip({ active, payload }: TooltipProps<number, string>) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload as Row;
  const lines: [string, PercentileKey][] = [
    ["95th", "p95"],
    ["75th", "p75"],
    ["Median", "p50"],
    ["25th", "p25"],
    ["5th", "p5"],
  ];
  return (
    <div className="chart-tooltip">
      <div className="chart-tooltip-title">Year {row.year}</div>
      {lines.map(([label, key]) => (
        <div key={key} className={`chart-tooltip-row${key === "p50" ? " strong" : ""}`}>
          <span>{label}</span>
          <span>{formatINRShort(row.values[key])}</span>
        </div>
      ))}
    </div>
  );
}

const animate =
  typeof window === "undefined" || !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function FanChart({ data, real }: Props) {
  const rows = buildRows(data, real);
  const goal =
    data.goal_amount_inr === null
      ? null
      : real
        ? data.goal_amount_inr / Math.pow(1 + data.assumptions.inflation_pct, data.goal_year)
        : data.goal_amount_inr;
  const hasWithdrawal = data.horizon_years > data.accumulation_years;
  const tickStep = data.horizon_years <= 12 ? 1 : data.horizon_years <= 30 ? 2 : 5;
  const xTicks = data.years.filter((y) => y % tickStep === 0);

  return (
    <div className="chart-wrap" role="img" aria-label="Fan chart of simulated corpus percentiles by year">
      <ResponsiveContainer width="100%" height={360}>
        <ComposedChart data={rows} margin={{ top: 16, right: 16, bottom: 8, left: 8 }}>
          <defs>
            <linearGradient id="median-gold" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0" stopColor="#9b7a2f" />
              <stop offset="0.6" stopColor="#f5dc93" />
              <stop offset="1" stopColor="#fff6d6" />
            </linearGradient>
            <filter id="median-glow" x="-10%" y="-50%" width="120%" height="200%">
              <feGaussianBlur stdDeviation="3" result="b" />
              <feMerge>
                <feMergeNode in="b" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis
            dataKey="year"
            type="number"
            domain={[0, "dataMax"]}
            allowDecimals={false}
            ticks={xTicks}
            interval="preserveStartEnd"
            tickLine={false}
            axisLine={{ stroke: "var(--axis)" }}
            tick={{ fill: "var(--text-muted)", fontSize: 12 }}
            label={{ value: "Year", position: "insideBottomRight", offset: -4, fill: "var(--text-muted)", fontSize: 12 }}
          />
          <YAxis
            tickFormatter={formatAxis}
            tickLine={false}
            axisLine={false}
            width={64}
            tick={{ fill: "var(--text-muted)", fontSize: 12 }}
          />
          <Tooltip content={<FanTooltip />} cursor={{ stroke: "var(--axis)", strokeWidth: 1 }} />
          <Area type="monotone" dataKey="outer" stroke="none" fill="var(--band-outer)" fillOpacity={1} isAnimationActive={animate} animationDuration={1100} animationEasing="ease-out" name="5th–95th" />
          <Area type="monotone" dataKey="mid" stroke="none" fill="var(--band-mid)" fillOpacity={1} isAnimationActive={animate} animationDuration={1100} animationEasing="ease-out" name="10th–90th" />
          <Area type="monotone" dataKey="inner" stroke="none" fill="var(--band-inner)" fillOpacity={1} isAnimationActive={animate} animationDuration={1100} animationEasing="ease-out" name="25th–75th" />
          <Line type="monotone" dataKey="p50" stroke="url(#median-gold)" strokeWidth={2.5} filter="url(#median-glow)" dot={false} isAnimationActive={animate} animationDuration={1100} animationEasing="ease-out" name="Median" />
          {hasWithdrawal && (
            <ReferenceLine
              x={data.accumulation_years}
              stroke="var(--axis)"
              strokeDasharray="2 4"
              label={{ value: "Retirement", position: "insideTopLeft", fill: "var(--text-muted)", fontSize: 12 }}
            />
          )}
          {goal !== null && (
            <ReferenceLine
              y={goal}
              stroke="var(--goal)"
              strokeWidth={1.5}
              strokeDasharray="6 4"
              label={{
                value: `Goal ${formatINRShort(goal)}${real ? " (today's ₹)" : ""}`,
                position: "insideTopRight",
                fill: "var(--text)",
                fontSize: 12,
              }}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
      <ul className="legend" aria-label="Legend">
        <li><span className="swatch" style={{ background: "var(--band-outer)" }} />5th–95th</li>
        <li><span className="swatch" style={{ background: "var(--band-mid)" }} />10th–90th</li>
        <li><span className="swatch" style={{ background: "var(--band-inner)" }} />25th–75th</li>
        <li><span className="swatch line" style={{ background: "var(--median)" }} />Median</li>
        {goal !== null && <li><span className="swatch dashed" />Goal</li>}
      </ul>
    </div>
  );
}
