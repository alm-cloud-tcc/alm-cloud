/** Locale-aware formatting helpers (pt-BR) shared across the app. */

const BRL = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
  maximumFractionDigits: 0,
});

const BRL_CENTS = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Full currency, no cents (e.g. `R$ 1.234.567`). */
export function currency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return BRL.format(value);
}

/** Full currency with cents. */
export function currencyCents(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return BRL_CENTS.format(value);
}

/** Compact currency in billions/millions/thousands (e.g. `R$ 1,23 mi`). */
export function currencyCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  const sign = value < 0 ? '-' : '';
  const abs = Math.abs(value);
  if (abs >= 1e9) return `${sign}R$ ${number(abs / 1e9, 2)} bi`;
  if (abs >= 1e6) return `${sign}R$ ${number(abs / 1e6, 2)} mi`;
  if (abs >= 1e3) return `${sign}R$ ${number(abs / 1e3, 1)} mil`;
  return currency(value);
}

/** Plain number with a fixed number of decimals. */
export function number(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

/** Percentage from a decimal ratio (0.11 → `11,00%`). */
export function percent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return `${number(value * 100, digits)}%`;
}

/** Percentage from an already-scaled value (11 → `11,00%`). */
export function percentPoints(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return `${number(value, digits)}%`;
}

/** Signed number with an explicit leading + / - sign. */
export function signed(value: number, digits = 2, withPlus = true): string {
  if (Number.isNaN(value)) return '-';
  const s = number(Math.abs(value), digits);
  if (value < 0) return `-${s}`;
  return withPlus ? `+${s}` : s;
}

/** Rate shift as percentage points (100 bps = 1 p.p.). Input stays in basis points from the API. */
export function rateShiftFromBps(basisPoints: number | null | undefined): string {
  if (basisPoints === null || basisPoints === undefined || Number.isNaN(basisPoints)) return '-';
  const pp = basisPoints / 100;
  if (pp === 0) return '0 p.p.';
  return `${signed(pp, 2)} p.p.`;
}

/** @deprecated Use {@link rateShiftFromBps}. */
export function bps(value: number): string {
  return rateShiftFromBps(value);
}

/** Number of years (e.g. `8,42 anos`). */
export function years(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  return `${number(value, 2)} anos`;
}
