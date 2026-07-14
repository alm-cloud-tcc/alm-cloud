import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { InterestRateService } from '../../core/services/interest-rate.service';
import { CatalogService } from '../../core/services/catalog.service';
import { NotificationService } from '../../core/services/notification.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';
import { Assumption, BalanceMetrics, Liability, Portfolio, SensitivityRow } from '../../core/models';
import { currency, currencyCompact, number, rateShiftFromBps, years } from '../../shared/util/format.util';
import { liabilityOptionLabel, pickDefaultCatalogId } from '../../shared/util/catalog.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { MetricCard } from '../../shared/components/metric-card/metric-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { Loading } from '../../shared/components/loading/loading';
import { LineChart } from '../../shared/components/charts/line-chart';
import { LineSeries } from '../../shared/components/charts/chart.models';

@Component({
  selector: 'app-interest-rate',
  imports: [
    MatIconModule,
    MatFormFieldModule,
    MatSelectModule,
    MatProgressSpinnerModule,
    PageHeader,
    Explainer,
    SectionCard,
    MetricCard,
    EmptyState,
    Loading,
    LineChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './interest-rate.html',
  styleUrl: './interest-rate.scss',
})
export class InterestRate {
  private readonly service = inject(InterestRateService);
  private readonly catalog = inject(CatalogService);
  private readonly notify = inject(NotificationService);

  // formatting
  protected readonly fmt = currency;
  protected readonly fmtCompact = currencyCompact;
  protected readonly num = number;
  protected readonly yrs = years;
  protected readonly shiftFmt = rateShiftFromBps;
  protected readonly liabilityLabel = (l: Liability) => liabilityOptionLabel(l, this.fmt);

  // catalog + selection
  protected readonly portfolios = signal<Portfolio[]>([]);
  protected readonly liabilities = signal<Liability[]>([]);
  protected readonly assumptions = signal<Assumption[]>([]);
  protected readonly portfolioId = signal<number | null>(null);
  protected readonly liabilityId = signal<number | null>(null);
  protected readonly assumptionId = signal<number | null>(null);

  protected readonly loadingCatalog = signal(true);
  protected readonly calculating = signal(false);

  // results
  protected readonly metrics = signal<BalanceMetrics | null>(null);
  protected readonly parallel = signal<SensitivityRow[]>([]);
  protected readonly nonparallel = signal<SensitivityRow[]>([]);

  protected readonly ready = computed(
    () => this.portfolioId() != null && this.liabilityId() != null && this.assumptionId() != null,
  );

  protected readonly surplusSeries = computed<LineSeries[]>(() => [
    {
      name: 'Saldo patrimonial',
      color: 'var(--alm-c3)',
      points: this.parallel().map((r) => ({ x: r.shift_bps!, y: r.surplus })),
    },
  ]);

  protected readonly pvSeries = computed<LineSeries[]>(() => [
    {
      name: 'Ativos (PV)',
      color: 'var(--alm-c1)',
      points: this.parallel().map((r) => ({ x: r.shift_bps!, y: r.assets_pv })),
    },
    {
      name: 'Passivos (PV)',
      color: 'var(--alm-c2)',
      points: this.parallel().map((r) => ({ x: r.shift_bps!, y: r.liabilities_pv })),
    },
  ]);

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
    const query = {
      portfolio_id: this.portfolioId()!,
      liability_cohort_id: this.liabilityId()!,
      assumption_set_id: this.assumptionId()!,
    };
    forkJoin({
      metrics: this.service.persistedBalanceMetrics(query),
      parallel: this.service.persistedSensitivity(query),
      nonparallel: this.service.persistedNonparallelSensitivity(query),
    }).subscribe({
      next: ({ metrics, parallel, nonparallel }) => {
        this.metrics.set(metrics);
        this.parallel.set(parallel);
        this.nonparallel.set(nonparallel);
        this.calculating.set(false);
      },
      error: (err) => {
        this.calculating.set(false);
        this.notify.error(extractApiError(err, 'Falha no cálculo do balanço.'));
      },
    });
  }
}
