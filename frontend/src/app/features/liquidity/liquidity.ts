import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';

import { LiquidityService } from '../../core/services/liquidity.service';
import { CatalogService } from '../../core/services/catalog.service';
import { NotificationService } from '../../core/services/notification.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';
import {
  Assumption,
  Liability,
  LiquidityBucket,
  LiquiditySummary,
  Portfolio,
} from '../../core/models';
import { currency, currencyCompact, number } from '../../shared/util/format.util';
import { liabilityOptionLabel, pickDefaultCatalogId } from '../../shared/util/catalog.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { MetricCard } from '../../shared/components/metric-card/metric-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { Loading } from '../../shared/components/loading/loading';
import { LineChart } from '../../shared/components/charts/line-chart';
import { BarChart } from '../../shared/components/charts/bar-chart';
import { BarDatum, LineSeries } from '../../shared/components/charts/chart.models';

@Component({
  selector: 'app-liquidity',
  imports: [
    MatIconModule,
    MatFormFieldModule,
    MatSelectModule,
    PageHeader,
    Explainer,
    SectionCard,
    MetricCard,
    EmptyState,
    Loading,
    LineChart,
    BarChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './liquidity.html',
  styleUrl: './liquidity.scss',
})
export class Liquidity {
  private readonly service = inject(LiquidityService);
  private readonly catalog = inject(CatalogService);
  private readonly notify = inject(NotificationService);

  protected readonly fmt = currency;
  protected readonly fmtCompact = currencyCompact;
  protected readonly num = number;
  protected readonly liabilityLabel = (l: Liability) => liabilityOptionLabel(l, this.fmt);
  protected readonly periodFmt = (v: number) => `Ano ${v}`;
  protected readonly ratioFmt = (v: number | null) => (v == null ? '—' : number(v, 2));

  protected readonly portfolios = signal<Portfolio[]>([]);
  protected readonly liabilities = signal<Liability[]>([]);
  protected readonly assumptions = signal<Assumption[]>([]);
  protected readonly portfolioId = signal<number | null>(null);
  protected readonly liabilityId = signal<number | null>(null);
  protected readonly assumptionId = signal<number | null>(null);
  protected readonly horizon = signal<number | null>(20);

  protected readonly horizons: (number | null)[] = [10, 20, 30, null];
  protected readonly horizonLabel = (h: number | null) => (h == null ? 'Tudo' : `${h} anos`);

  protected readonly loadingCatalog = signal(true);
  protected readonly calculating = signal(false);

  protected readonly ladder = signal<LiquidityBucket[]>([]);
  protected readonly summary = signal<LiquiditySummary | null>(null);

  protected readonly ready = computed(
    () => this.portfolioId() != null && this.liabilityId() != null && this.assumptionId() != null,
  );

  protected readonly cumulativeSeries = computed<LineSeries[]>(() => [
    {
      name: 'Descasamento acumulado',
      color: 'var(--alm-c3)',
      points: this.ladder().map((r) => ({ x: r.period, y: r.cumulative_net })),
    },
  ]);

  protected readonly netBars = computed<BarDatum[]>(() =>
    this.ladder().map((r) => ({ label: `Ano ${r.period}`, value: r.net })),
  );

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
    this.service
      .persistedLadder({
        portfolio_id: this.portfolioId()!,
        liability_cohort_id: this.liabilityId()!,
        assumption_set_id: this.assumptionId()!,
        horizon: this.horizon() ?? undefined,
        bucket_width: 1,
      })
      .subscribe({
        next: (res) => {
          this.ladder.set(res.ladder);
          this.summary.set(res.summary);
          this.calculating.set(false);
        },
        error: (err) => {
          this.calculating.set(false);
          this.notify.error(extractApiError(err, 'Falha ao projetar a liquidez.'));
        },
      });
  }
}
