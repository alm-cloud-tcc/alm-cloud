import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';

import { DashboardService } from '../../core/services/dashboard.service';
import { CatalogService } from '../../core/services/catalog.service';
import { NotificationService } from '../../core/services/notification.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';
import {
  Assumption,
  CalculationRun,
  DashboardResult,
  Liability,
  Portfolio,
  ProjectionYear,
  getDashboardResult,
} from '../../core/models';
import { currency, currencyCompact, number, percent, rateShiftFromBps, years } from '../../shared/util/format.util';
import { liabilityOptionLabel, pickDefaultCatalogId } from '../../shared/util/catalog.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { MetricCard } from '../../shared/components/metric-card/metric-card';
import { Loading } from '../../shared/components/loading/loading';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { LineChart } from '../../shared/components/charts/line-chart';
import { BarChart } from '../../shared/components/charts/bar-chart';
import { LineSeries, BarDatum } from '../../shared/components/charts/chart.models';

const SCENARIO_SHORT: Record<string, string> = {
  alta_juros: 'Alta de juros',
  steepener: 'Steepening',
  choque_inflacao: 'Choque inflação',
};

@Component({
  selector: 'app-dashboard',
  imports: [
    MatIconModule,
    MatFormFieldModule,
    MatSelectModule,
    PageHeader,
    Explainer,
    SectionCard,
    MetricCard,
    Loading,
    EmptyState,
    LineChart,
    BarChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
})
export class Dashboard {
  private readonly dashboard = inject(DashboardService);
  private readonly catalog = inject(CatalogService);
  private readonly notify = inject(NotificationService);

  protected readonly portfolios = signal<Portfolio[]>([]);
  protected readonly liabilities = signal<Liability[]>([]);
  protected readonly assumptions = signal<Assumption[]>([]);

  // Selections as signals so `ready` and the disabled bindings stay reactive
  // (a computed reading a Reactive Form would never recompute in zoneless mode).
  protected readonly portfolioId = signal<number | null>(null);
  protected readonly liabilityId = signal<number | null>(null);
  protected readonly assumptionId = signal<number | null>(null);

  protected readonly loadingCatalog = signal(true);
  protected readonly calculating = signal(false);
  protected readonly run = signal<CalculationRun | null>(null);

  // formatting helpers exposed to the template
  protected readonly fmt = currency;
  protected readonly fmtCompact = currencyCompact;
  protected readonly num = number;
  protected readonly pct = percent;
  protected readonly yrs = years;
  protected readonly shiftFmt = rateShiftFromBps;
  protected readonly liabilityLabel = (l: Liability) => liabilityOptionLabel(l, this.fmt);

  protected readonly dashboardResult = computed((): DashboardResult | null => {
    const run = this.run();
    return run ? getDashboardResult(run.results) : null;
  });

  protected readonly metrics = computed(() => this.dashboardResult()?.metrics ?? null);

  protected readonly ready = computed(
    () => this.portfolioId() != null && this.liabilityId() != null && this.assumptionId() != null,
  );

  protected readonly surplusTone = computed(() => {
    const s = this.metrics()?.surplus ?? 0;
    return s >= 0 ? 'positive' : 'negative';
  });

  protected readonly sensitivitySeries = computed<LineSeries[]>(() => {
    const rows = this.dashboardResult()?.sensitivity ?? [];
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
  });

  protected readonly surplusSeries = computed<LineSeries[]>(() => {
    const rows = this.dashboardResult()?.sensitivity ?? [];
    return [
      {
        name: 'Saldo patrimonial',
        color: 'var(--alm-c3)',
        points: rows.map((r) => ({ x: r.shift_bps!, y: r.surplus })),
      },
    ];
  });

  protected readonly scenarioBars = computed<BarDatum[]>(() =>
    (this.dashboardResult()?.scenarios ?? []).map((s) => ({
      label: SCENARIO_SHORT[s.key] ?? s.name,
      value: s.surplus_change,
    })),
  );

  protected readonly scenarios = computed(() => this.dashboardResult()?.scenarios ?? []);
  protected readonly sensitivityRows = computed(() => this.dashboardResult()?.sensitivity ?? []);

  protected readonly projectionRows = computed<ProjectionYear[]>(
    () => this.dashboardResult()?.projection ?? [],
  );

  /** Benefit paid per year overlaid with the evolving saldo patrimonial. */
  protected readonly projectionSeries = computed<LineSeries[]>(() => {
    const rows = this.projectionRows();
    return [
      {
        name: 'Saldo patrimonial',
        color: 'var(--alm-c3)',
        points: rows.map((r) => ({ x: r.year, y: r.surplus })),
      },
      {
        name: 'Passivo pago no ano',
        color: 'var(--alm-c2)',
        points: rows.map((r) => ({ x: r.year, y: r.benefit })),
      },
    ];
  });

  /** Year-over-year variation of the saldo patrimonial. */
  protected readonly surplusChangeSeries = computed<LineSeries[]>(() => {
    const rows = this.projectionRows().filter((r) => r.year > 0);
    return [
      {
        name: 'Variação do saldo',
        color: 'var(--alm-c1)',
        points: rows.map((r) => ({ x: r.year, y: r.surplus_change })),
      },
    ];
  });

  constructor() {
    this.loadCatalog();
  }

  private loadCatalog(): void {
    this.loadingCatalog.set(true);
    forkJoin({
      portfolios: this.catalog.listPortfolios(),
      liabilities: this.catalog.listLiabilities(),
      assumptions: this.catalog.listAssumptions(),
    }).subscribe({
      next: ({ portfolios, liabilities, assumptions }) => {
        this.portfolios.set(portfolios);
        this.liabilities.set(liabilities);
        this.assumptions.set(assumptions);
        this.portfolioId.set(pickDefaultCatalogId(portfolios));
        this.liabilityId.set(pickDefaultCatalogId(liabilities));
        this.assumptionId.set(pickDefaultCatalogId(assumptions));
        this.loadingCatalog.set(false);
        if (this.ready()) {
          this.calculate();
        }
      },
      error: () => this.loadingCatalog.set(false),
    });
  }

  protected calculate(): void {
    if (!this.ready() || this.calculating()) {
      return;
    }
    this.calculating.set(true);
    this.dashboard.build(this.query()).subscribe({
      next: (run) => {
        this.run.set(run);
        this.calculating.set(false);
      },
      error: (err) => {
        this.calculating.set(false);
        this.notify.error(extractApiError(err, 'Falha ao calcular o dashboard.'));
      },
    });
  }

  protected formatDate(iso: string | null): string {
    if (!iso) return '-';
    const parsed = new Date(iso);
    return Number.isNaN(parsed.getTime()) ? iso : parsed.toLocaleString('pt-BR');
  }

  private query() {
    return {
      portfolio_id: this.portfolioId()!,
      liability_cohort_id: this.liabilityId()!,
      assumption_set_id: this.assumptionId()!,
    };
  }
}
