/** Indian number formatting (lakh / crore). */

const LAKH = 1e5;
const CRORE = 1e7;

const fullFmt = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

/** ₹12,34,56,789 */
export function formatINR(value: number): string {
  return fullFmt.format(value);
}

/** ₹1.23 Cr, ₹45.6 L, ₹9,500 */
export function formatINRShort(value: number, digits = 2): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= CRORE) {
    const cr = abs / CRORE;
    const fmt = new Intl.NumberFormat("en-IN", {
      maximumFractionDigits: cr >= 1000 ? 0 : digits,
    });
    return `${sign}₹${fmt.format(cr)} Cr`;
  }
  if (abs >= LAKH) return `${sign}₹${(abs / LAKH).toFixed(digits)} L`;
  return `${sign}${fullFmt.format(abs)}`;
}

/** Compact axis label: ₹2Cr, ₹50L, ₹10K */
export function formatAxis(value: number): string {
  if (value >= CRORE) return `₹${+(value / CRORE).toFixed(1)}Cr`;
  if (value >= LAKH) return `₹${+(value / LAKH).toFixed(1)}L`;
  if (value >= 1e3) return `₹${+(value / 1e3).toFixed(0)}K`;
  return `₹${value.toFixed(0)}`;
}

export function formatPct(value: number, digits = 1): string {
  return `${(value * 100).toFixed(digits)}%`;
}
