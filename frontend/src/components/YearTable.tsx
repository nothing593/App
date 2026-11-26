import type { SimulateResponse } from "../api";
import { formatINRShort } from "../format";

export function YearTable({ data, real }: { data: SimulateResponse; real: boolean }) {
  const b = real ? data.bands.real : data.bands.nominal;
  const rows = data.years.slice(1);
  return (
    <div className="table-wrap">
      <table>
        <caption>Year-end corpus {real ? "(today's ₹)" : "(nominal ₹)"}</caption>
        <thead>
          <tr>
            <th scope="col">Year</th>
            <th scope="col">10th pct</th>
            <th scope="col">Median</th>
            <th scope="col">90th pct</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((year) => (
            <tr key={year} className={year === data.accumulation_years && data.horizon_years > year ? "retire-row" : undefined}>
              <th scope="row">{year}</th>
              <td>{formatINRShort(b.p10[year])}</td>
              <td>{formatINRShort(b.p50[year])}</td>
              <td>{formatINRShort(b.p90[year])}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
