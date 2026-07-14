/**
 * Liquidity-ladder contracts.
 * Mirror of `/liquidity/*`.
 */
import { DashboardQuery } from './dashboard.models';

export interface LiquidityBucket {
  period: number;
  inflows: number;
  outflows: number;
  net: number;
  cumulative_net: number;
  coverage_ratio: number | null;
  shortfall: boolean;
}

export interface LiquiditySummary {
  horizon: number;
  total_inflows: number;
  total_outflows: number;
  total_coverage_ratio: number | null;
  shortfall_periods: number;
  first_shortfall_period: number | null;
  min_coverage_ratio: number | null;
}

export interface LiquidityLadder {
  ladder: LiquidityBucket[];
  summary: LiquiditySummary;
}

export interface LiquidityPersistedQuery extends DashboardQuery {
  horizon?: number;
  bucket_width?: number;
}
