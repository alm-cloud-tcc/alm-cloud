/** Shared data shapes for the hand-rolled SVG charts. */

export interface LinePoint {
  x: number;
  y: number;
}

export interface LineSeries {
  name: string;
  color: string;
  points: LinePoint[];
}

export interface BarDatum {
  label: string;
  value: number;
  /** Optional explicit colour; otherwise sign-based (green/red). */
  color?: string;
}

export interface DonutSlice {
  label: string;
  value: number;
  color: string;
}
