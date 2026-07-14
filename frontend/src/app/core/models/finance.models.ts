/**
 * Interest-rate risk contracts.
 * These mirror the Pydantic schemas exposed by `/interest-rate/*`.
 */

/** A single point of an annually-compounded zero (spot) curve. */
export interface CurvePoint {
  /** Maturity in years (> 0). */
  tenor: number;
  /** Annual spot rate as a decimal (e.g. 0.11 = 11%). */
  rate: number;
}

export interface YieldCurve {
  points: CurvePoint[];
}

/** A dated cash flow: `amount` occurring at `time` years from valuation. */
export interface CashFlow {
  time: number;
  amount: number;
}

// --- present value ------------------------------------------------- //
export interface PresentValueRequest {
  cash_flows: CashFlow[];
  curve: YieldCurve;
}

export interface PresentValueResponse {
  present_value: number;
}

// --- duration & convexity ------------------------------------------ //
export interface DurationRequest {
  cash_flows: CashFlow[];
  curve: YieldCurve;
}

export interface DurationResponse {
  present_value: number;
  macaulay_duration: number;
  modified_duration: number;
  convexity: number;
  effective_duration: number;
  effective_convexity: number;
}

/** Common asset/liability + curve payload shared by balance-level endpoints. */
export interface BalanceInput {
  assets: CashFlow[];
  liabilities: CashFlow[];
  curve: YieldCurve;
}

export interface BalanceMetrics {
  assets_pv: number;
  liabilities_pv: number;
  surplus: number;
  funding_ratio: number;
  assets_duration: number;
  liabilities_duration: number;
  net_duration: number;
  duration_gap: number;
  assets_convexity: number;
  liabilities_convexity: number;
}

// --- curve sensitivity --------------------------------------------- //
export interface SensitivityRequest extends BalanceInput {
  shifts_bps?: number[];
}

export interface SensitivityRow {
  label: string;
  shift_bps: number | null;
  short_shift_bps?: number | null;
  long_shift_bps?: number | null;
  assets_pv: number;
  liabilities_pv: number;
  surplus: number;
  surplus_change: number;
  surplus_change_pct: number;
}
