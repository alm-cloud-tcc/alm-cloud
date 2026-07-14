/**
 * Catalog contracts: portfolios (assets), liability cohorts and versioned
 * assumption sets. These back the dashboard/report flows and are the
 * versioned source of truth for calculations.
 */

export type InstrumentType =
  | 'fixed_rate_bond'
  | 'zero_coupon_bond'
  | 'inflation_linked_bond'
  | 'equity_spot';

export type Market = 'tesouro' | 'b3_equity';

export interface InstrumentIn {
  name: string;
  instrument_type: InstrumentType;
  asset_class: string;
  market: Market;
  ticker?: string | null;
  face_value: number;
  coupon_rate: number;
  maturity_years: number;
  frequency: number;
  quantity: number;
}

export interface InstrumentOut extends InstrumentIn {
  id: number;
}

export interface PortfolioIn {
  name: string;
  description?: string | null;
  instruments: InstrumentIn[];
}

export interface Portfolio {
  id: number;
  name: string;
  description: string | null;
  instruments: InstrumentOut[];
}

export interface LiabilityIn {
  name: string;
  description?: string | null;
  /** Headcount decomposition: annual_payment = participants * avg_benefit. */
  participants?: number | null;
  avg_benefit?: number | null;
  annual_payment: number;
  start_year: number;
  end_year: number;
  growth_rate: number;
}

export interface Liability extends LiabilityIn {
  id: number;
}

export interface AssumptionIn {
  name: string;
  description?: string | null;
  /** Map of tenor (years, as string keys) -> annual spot rate (decimal). */
  curve: Record<string, number>;
  selic_rate?: number | null;
  inflation_rate?: number | null;
}

export interface Assumption {
  id: number;
  name: string;
  version: number;
  description: string | null;
  curve: Record<string, number>;
  selic_rate: number | null;
  inflation_rate: number | null;
  is_active: boolean;
}
