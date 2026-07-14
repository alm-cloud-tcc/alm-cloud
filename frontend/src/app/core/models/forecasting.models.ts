/** API contracts for the comparative forecasting study (modelos preditivos). */

export interface ForecastMetricRow {
  horizon: number;
  model: string;
  rmse: number;
  mae: number;
  r2: number;
  mape_price: number;
  directional_accuracy: number;
  n: number;
  train_seconds: number;
  infer_seconds: number;
  rmse_std_folds: number;
  dm_stat_vs_naive: number | null;
  dm_pvalue_vs_naive: number | null;
}

export interface FeatureSelectionRow {
  horizon: number;
  feature: string;
  rf_importance: number;
  f_score: number;
  mutual_info: number;
  selected: boolean;
}

export interface ForecastSensitivityRow {
  horizon: number;
  feature: string;
  sensitivity_range: number;
}

export interface FeatureRankRow {
  horizon: number;
  feature: string;
  mean_abs_shap: number;
  permutation_importance: number;
}

export interface LatestForecastRow {
  horizon: number;
  asset: string;
  base_date: string;
  model: string;
  predicted_return: number;
  base_price: number;
  predicted_price: number;
}

export interface ForecastSnapshotMetadata {
  tickers: string[];
  period?: string;
  price_start: string;
  price_end: string;
  n_price_dates: number;
  macro_start: string;
  macro_end: string;
  collected_at: string;
  sources: Record<string, string>;
}

export interface ForecastResults {
  generated_at: string;
  metadata: ForecastSnapshotMetadata;
  horizons: number[];
  aggregate: ForecastMetricRow[];
  per_fold: Array<Record<string, number | string>>;
  feature_ranking: FeatureRankRow[];
  feature_selection: FeatureSelectionRow[];
  sensitivity: ForecastSensitivityRow[];
  latest_forecast: LatestForecastRow[];
  figures: string[];
}

export type ForecastRunState = 'idle' | 'running' | 'done' | 'failed' | 'stale' | 'unknown';

export interface ForecastStatus {
  state: ForecastRunState;
  updated_at?: string;
  generated_at?: string;
  started_at?: string;
  pid?: number;
  trigger?: string;
  error?: string;
}
