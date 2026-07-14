/**
 * Dashboard & report contracts.
 * Mirror of `/dashboard` and `/dashboard/runs`.
 */
import { BalanceMetrics, SensitivityRow } from './finance.models';
import { ScenarioResult, SelicRow } from './scenario.models';

export interface DashboardQuery {
  portfolio_id: number;
  liability_cohort_id: number;
  assumption_set_id: number;
}

/** One year of the run-off projection (benefit paid + evolving saldo patrimonial). */
export interface ProjectionYear {
  year: number;
  benefit: number;
  assets: number;
  liabilities: number;
  surplus: number;
  surplus_change: number;
}

/** The consolidated payload produced by `DashboardService.build` on the API. */
export interface DashboardResult {
  metrics: BalanceMetrics;
  sensitivity: SensitivityRow[];
  nonparallel_sensitivity: SensitivityRow[];
  scenarios: ScenarioResult[];
  selic_sensitivity: SelicRow[];
  projection?: ProjectionYear[];
}

/** An immutable calculation-run audit record. */
export interface CalculationRun {
  id: number;
  kind: string;
  assumption_version: number | null;
  results: DashboardResult | Record<string, unknown>;
  created_by: string | null;
  created_at: string | null;
}

export function isDashboardResult(
  results: DashboardResult | Record<string, unknown>,
): results is DashboardResult {
  return (
    typeof results === 'object' &&
    results !== null &&
    'metrics' in results &&
    'sensitivity' in results &&
    'scenarios' in results
  );
}

export function getDashboardResult(
  results: DashboardResult | Record<string, unknown>,
): DashboardResult | null {
  return isDashboardResult(results) ? results : null;
}

export function getDashboardMetrics(
  results: DashboardResult | Record<string, unknown>,
): BalanceMetrics | null {
  if (typeof results !== 'object' || results === null || !('metrics' in results)) {
    return null;
  }
  return results.metrics as BalanceMetrics;
}

export interface AuditSummary {
  application: string;
  version: string;
  generated_by: string;
  run_count: number;
  runs_by_kind: Record<string, number>;
  latest_run: { id: number; kind: string; created_at: string | null } | null;
}
