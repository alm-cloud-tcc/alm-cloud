import { Liability } from '../../core/models';

/** Prefer the most recently created catalog row (last in API order). */
export function pickDefaultCatalogId<T extends { id: number }>(items: T[]): number | null {
  return items.at(-1)?.id ?? null;
}

/** Human-readable label for liability selectors in analysis screens. */
export function liabilityOptionLabel(l: Liability, fmt: (value: number) => string): string {
  return `${l.name} · ${fmt(l.annual_payment)}/ano · anos ${l.start_year}–${l.end_year}`;
}

/**
 * Convert calendar-year horizons (2026…2050) to years-from-valuation (1…N).
 * The domain discounts flows at t = years from today, not Gregorian years.
 */
export function normalizeLiabilityHorizon(
  startYear: number,
  endYear: number,
): { start_year: number; end_year: number; converted: boolean } {
  const base = new Date().getFullYear();
  if (startYear >= 1900 || endYear >= 1900) {
    let start = startYear - base;
    let end = endYear - base;
    if (start < 1) start = 1;
    if (end < start) end = start;
    return { start_year: start, end_year: end, converted: true };
  }
  return { start_year: startYear, end_year: endYear, converted: false };
}
