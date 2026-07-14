/**
 * Scenario & SELIC-sensitivity contracts.
 * Mirror of `/scenarios/*`.
 */
import { BalanceInput } from './finance.models';

// --- SELIC sensitivity --------------------------------------------- //
export interface SelicRequest extends BalanceInput {
  deltas_bps?: number[];
}

export interface SelicRow {
  delta_bps: number;
  assets_pv: number;
  liabilities_pv: number;
  surplus: number;
  surplus_change: number;
}

// --- pre-defined adverse scenarios --------------------------------- //
export type ScenarioRequest = BalanceInput;

export interface ScenarioResult {
  key: string;
  name: string;
  assets_pv: number;
  liabilities_pv: number;
  surplus: number;
  surplus_change: number;
  net_duration: number;
}
