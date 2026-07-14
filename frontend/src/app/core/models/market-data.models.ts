import { Assumption, InstrumentType, Market } from './catalog.models';

export interface MarketAssumptionImportRequest {
  name: string;
  description?: string | null;
}

export interface MarketAssumptionImportResponse {
  assumption: Assumption;
  source_metadata: Record<string, string | boolean | number>;
}

/** Live SELIC/IPCA and derived curve from Bacen SGS (preview only, not persisted). */
export interface BacenSnapshot {
  selic_rate: number;
  inflation_rate: number;
  curve: Record<string, number>;
  sources: Record<string, string>;
}

/** A real market security (Tesouro Direto title or B3 equity) returned by search. */
export interface Security {
  market: Market;
  ticker: string;
  name: string;
  instrument_type: InstrumentType;
  unit_price: number;
  coupon_rate: number;
  maturity_years: number;
  frequency: number;
  annual_rate: number | null;
  currency: string;
}
