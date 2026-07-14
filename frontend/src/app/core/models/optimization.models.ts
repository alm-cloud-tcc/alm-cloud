/**
 * Markowitz mean-variance optimisation contracts.
 * Mirror of `/optimization/markowitz`.
 */
export interface OptimizationRequest {
  /** n x n covariance matrix. */
  covariance: number[][];
  expected_returns?: number[] | null;
  target_return?: number | null;
  lower_bounds?: number[] | null;
  upper_bounds?: number[] | null;
  long_only: boolean;
}

export interface OptimizationResponse {
  weights: number[];
  expected_return: number;
  variance: number;
  volatility: number;
  success: boolean;
  message: string;
}

export interface PortfolioOptimizationRequest {
  portfolio_id: number;
  tickers?: string[] | null;
  target_return?: number | null;
  max_weight: number;
}

export interface PortfolioOptimizationResponse extends OptimizationResponse {
  asset_names: string[];
  tickers: string[];
  lower_bounds: number[];
  upper_bounds: number[];
  source_metadata: Record<string, string | boolean | number>;
  current_weights: number[];
  current_expected_return: number;
  current_variance: number;
  current_volatility: number;
}

/**
 * ALM-native (liability-driven) immunisation contracts.
 * Mirror of `/optimization/immunization`.
 */
export interface ImmunizationRequest {
  portfolio_id: number;
  liability_cohort_id: number;
  assumption_set_id: number;
  max_weight: number;
}

export interface ImmunizationAssetRow {
  name: string;
  ticker: string | null;
  present_value: number;
  duration: number;
  current_weight: number;
  optimal_weight: number;
}

export interface ImmunizationResponse {
  assets: ImmunizationAssetRow[];
  assets_pv: number;
  liabilities_pv: number;
  funding_ratio: number;
  liabilities_duration: number;
  assets_duration_before: number;
  assets_duration_after: number;
  duration_gap_before: number;
  duration_gap_after: number;
  surplus_volatility_before: number;
  surplus_volatility_after: number;
  success: boolean;
  message: string;
}
