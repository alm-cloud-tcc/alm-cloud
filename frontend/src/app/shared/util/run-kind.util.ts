/** Human-readable labels and colours for calculation-run kinds. */
export const RUN_KIND_LABELS: Record<string, string> = {
  balance_dashboard: 'Dashboard',
  report_pdf: 'Relatório PDF',
  optimization_markowitz_portfolio: 'Otimização Markowitz',
  optimization_immunization: 'Imunização ALM',
  scenario_selic: 'Cenário SELIC',
  scenario_adverse: 'Cenários adversos',
  interest_rate_balance_metrics: 'Risco de juros',
  interest_rate_sensitivity: 'Sensibilidade paralela',
  interest_rate_nonparallel_sensitivity: 'Sensibilidade não paralela',
};

export const RUN_KIND_COLORS: Record<string, string> = {
  balance_dashboard: 'var(--alm-c1)',
  report_pdf: 'var(--alm-c4)',
  optimization_markowitz_portfolio: 'var(--alm-c6)',
  optimization_immunization: 'var(--alm-c3)',
  scenario_selic: 'var(--alm-c2)',
  scenario_adverse: 'var(--alm-c5)',
  interest_rate_balance_metrics: 'var(--alm-c1)',
  interest_rate_sensitivity: 'var(--alm-c6)',
  interest_rate_nonparallel_sensitivity: 'var(--alm-c4)',
};

export function runKindLabel(kind: string): string {
  return RUN_KIND_LABELS[kind] ?? kind.replace(/_/g, ' ');
}

export function runKindColor(kind: string, index = 0): string {
  const palette = [
    'var(--alm-c1)',
    'var(--alm-c2)',
    'var(--alm-c3)',
    'var(--alm-c4)',
    'var(--alm-c5)',
    'var(--alm-c6)',
  ];
  return RUN_KIND_COLORS[kind] ?? palette[index % palette.length];
}
