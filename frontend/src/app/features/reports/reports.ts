import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { DashboardService } from '../../core/services/dashboard.service';
import { NotificationService } from '../../core/services/notification.service';
import {
  AuditSummary,
  BalanceMetrics,
  CalculationRun,
  SensitivityRow,
  getDashboardMetrics,
  getDashboardResult,
} from '../../core/models';
import {
  currency,
  currencyCompact,
  number,
  percent,
  years,
} from '../../shared/util/format.util';
import { runKindColor, runKindLabel } from '../../shared/util/run-kind.util';
import { exportReportsPdf, ReportsPdfInput, ReportsPdfRunRow } from '../../shared/util/reports-pdf.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { Loading } from '../../shared/components/loading/loading';
import { MetricCard } from '../../shared/components/metric-card/metric-card';
import { BarChart } from '../../shared/components/charts/bar-chart';
import { LineChart } from '../../shared/components/charts/line-chart';
import { DonutChart } from '../../shared/components/charts/donut-chart';
import { BarDatum, DonutSlice, LineSeries } from '../../shared/components/charts/chart.models';

const SCENARIO_SHORT: Record<string, string> = {
  alta_juros: 'Alta de juros',
  steepener: 'Steepening',
  choque_inflacao: 'Choque inflação',
};

@Component({
  selector: 'app-reports',
  imports: [
    MatButtonModule,
    MatIconModule,
    MatProgressSpinnerModule,
    PageHeader,
    Explainer,
    SectionCard,
    EmptyState,
    Loading,
    MetricCard,
    BarChart,
    LineChart,
    DonutChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './reports.html',
  styleUrl: './reports.scss',
})
export class Reports {
  private readonly dashboard = inject(DashboardService);
  private readonly notify = inject(NotificationService);

  protected readonly runs = signal<CalculationRun[]>([]);
  protected readonly summary = signal<AuditSummary | null>(null);
  protected readonly loading = signal(true);
  protected readonly exporting = signal(false);
  protected readonly expanded = signal<number | null>(null);

  protected readonly fmt = currency;
  protected readonly fmtCompact = currencyCompact;
  protected readonly num = number;
  protected readonly pct = percent;
  protected readonly yrs = years;
  protected readonly shiftFmt = (bps: number) => `${(bps / 100).toFixed(2)} p.p.`;
  protected readonly kindLabel = runKindLabel;

  protected readonly count = computed(() => this.runs().length);

  protected readonly kindCount = computed(() => {
    const kinds = this.summary()?.runs_by_kind ?? {};
    return Object.keys(kinds).length;
  });

  protected readonly kindDonut = computed<DonutSlice[]>(() => {
    const kinds = this.summary()?.runs_by_kind ?? {};
    return Object.entries(kinds).map(([kind, value], i) => ({
      label: runKindLabel(kind),
      value,
      color: runKindColor(kind, i),
    }));
  });

  /** Dashboard runs with metrics, oldest first for timeline charts. */
  protected readonly dashboardHistory = computed(() =>
    [...this.runs()]
      .filter((r) => r.kind === 'balance_dashboard' && this.metricsFor(r))
      .reverse()
      .slice(-12),
  );

  protected readonly surplusHistorySeries = computed<LineSeries[]>(() => {
    const rows = this.dashboardHistory();
    if (rows.length < 2) return [];
    return [
      {
        name: 'Saldo patrimonial',
        color: 'var(--alm-c3)',
        points: rows.map((r, i) => ({ x: i + 1, y: this.metricsFor(r)!.surplus })),
      },
    ];
  });

  protected readonly fundingHistorySeries = computed<LineSeries[]>(() => {
    const rows = this.dashboardHistory();
    if (rows.length < 2) return [];
    return [
      {
        name: 'Índice de cobertura',
        color: 'var(--alm-c1)',
        points: rows.map((r, i) => ({
          x: i + 1,
          y: this.metricsFor(r)!.funding_ratio * 100,
        })),
      },
    ];
  });

  constructor() {
    this.load();
  }

  protected load(): void {
    this.loading.set(true);
    forkJoin({
      runs: this.dashboard.listRuns(),
      summary: this.dashboard.auditSummary(),
    }).subscribe({
      next: ({ runs, summary }) => {
        this.runs.set(runs);
        this.summary.set(summary);
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  protected async exportPdf(): Promise<void> {
    if (this.exporting() || !this.count()) {
      return;
    }
    this.exporting.set(true);
    try {
      await exportReportsPdf(this.buildPdfInput());
      this.notify.success('Relatório PDF exportado.');
    } catch {
      this.notify.error('Falha ao exportar o relatório PDF.');
    } finally {
      this.exporting.set(false);
    }
  }

  protected toggle(id: number): void {
    this.expanded.update((cur) => (cur === id ? null : id));
  }

  protected metricsFor(run: CalculationRun): BalanceMetrics | null {
    return getDashboardMetrics(run.results);
  }

  protected sensitivityFor(run: CalculationRun): SensitivityRow[] {
    return getDashboardResult(run.results)?.sensitivity ?? [];
  }

  protected scenarioBars(run: CalculationRun): BarDatum[] {
    return (getDashboardResult(run.results)?.scenarios ?? []).map((s) => ({
      label: SCENARIO_SHORT[s.key] ?? s.name,
      value: s.surplus_change,
    }));
  }

  protected surplusSeries(run: CalculationRun): LineSeries[] {
    const rows = this.sensitivityFor(run);
    if (!rows.length) return [];
    return [
      {
        name: 'Saldo patrimonial',
        color: 'var(--alm-c3)',
        points: rows.map((r) => ({ x: r.shift_bps!, y: r.surplus })),
      },
    ];
  }

  protected balanceSeries(run: CalculationRun): LineSeries[] {
    const rows = this.sensitivityFor(run);
    if (!rows.length) return [];
    return [
      {
        name: 'Ativos (PV)',
        color: 'var(--alm-c1)',
        points: rows.map((r) => ({ x: r.shift_bps!, y: r.assets_pv })),
      },
      {
        name: 'Passivos (PV)',
        color: 'var(--alm-c2)',
        points: rows.map((r) => ({ x: r.shift_bps!, y: r.liabilities_pv })),
      },
    ];
  }

  protected kindBarColor(kind: string): string {
    const idx = Object.keys(this.summary()?.runs_by_kind ?? {}).indexOf(kind);
    return runKindColor(kind, Math.max(0, idx));
  }

  protected formatDate(iso: string | null): string {
    if (!iso) return '-';
    const parsed = new Date(iso);
    return Number.isNaN(parsed.getTime()) ? iso : parsed.toLocaleString('pt-BR');
  }

  protected formatShortDate(iso: string | null): string {
    if (!iso) return '-';
    const parsed = new Date(iso);
    return Number.isNaN(parsed.getTime())
      ? iso
      : parsed.toLocaleDateString('pt-BR', {
          day: '2-digit',
          month: 'short',
          hour: '2-digit',
          minute: '2-digit',
        });
  }

  private buildPdfInput(): ReportsPdfInput {
    const summary = this.summary();
    const latest = summary?.latest_run;

    return {
      generatedAt: new Date().toLocaleString('pt-BR'),
      summary: {
        totalRuns: this.num(this.count(), 0),
        kindCount: this.num(this.kindCount(), 0),
        latestRun: latest ? this.formatShortDate(latest.created_at) : '-',
        latestKind: latest ? runKindLabel(latest.kind) : '-',
      },
      kindDistribution: this.kindDonut().map((slice) => ({
        label: slice.label,
        count: this.num(slice.value, 0),
      })),
      surplusHistory: this.dashboardHistory().map((run, i) => {
        const m = this.metricsFor(run)!;
        return {
          index: String(i + 1),
          surplus: this.fmtCompact(m.surplus),
          funding: this.num(m.funding_ratio * 100, 2),
        };
      }),
      runs: this.runs().map((run) => this.runToPdfRow(run)),
    };
  }

  private runToPdfRow(run: CalculationRun): ReportsPdfRunRow {
    const metrics = this.metricsFor(run);
    const sensitivity = this.sensitivityFor(run);
    const scenarios = getDashboardResult(run.results)?.scenarios ?? [];

    const row: ReportsPdfRunRow = {
      id: String(run.id),
      kind: runKindLabel(run.kind),
      assumptionVersion: run.assumption_version != null ? `v${run.assumption_version}` : '-',
      funding: metrics ? this.pct(metrics.funding_ratio) : '-',
      surplus: metrics ? this.fmtCompact(metrics.surplus) : '-',
      netDuration: metrics ? this.num(metrics.net_duration, 2) : '-',
      createdBy: run.created_by || '-',
      createdAt: this.formatDate(run.created_at),
    };

    if (metrics) {
      row.detail = {
        metrics: [
          { label: 'Indice de cobertura', value: this.pct(metrics.funding_ratio) },
          { label: 'Saldo patrimonial', value: this.fmtCompact(metrics.surplus) },
          { label: 'Duration liquida', value: this.yrs(metrics.net_duration) },
          { label: 'PV dos passivos', value: this.fmtCompact(metrics.liabilities_pv) },
          { label: 'PV dos ativos', value: this.fmtCompact(metrics.assets_pv) },
        ],
        sensitivity: sensitivity.map((s) => ({
          label: s.label,
          surplus: this.fmt(s.surplus),
          changePct: this.num(s.surplus_change_pct, 2) + '%',
        })),
        scenarios: scenarios.map((s) => ({
          label: SCENARIO_SHORT[s.key] ?? s.name,
          change: this.fmtCompact(s.surplus_change),
        })),
        balanceSensitivity: sensitivity.map((s) => ({
          label: s.label,
          assets: this.fmt(s.assets_pv),
          liabilities: this.fmt(s.liabilities_pv),
        })),
      };
    }

    return row;
  }
}
