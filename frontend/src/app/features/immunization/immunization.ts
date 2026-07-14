import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';
import { FormsModule } from '@angular/forms';

import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';

import { OptimizationService } from '../../core/services/optimization.service';
import { CatalogService } from '../../core/services/catalog.service';
import { NotificationService } from '../../core/services/notification.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';
import { Assumption, ImmunizationResponse, Liability, Portfolio } from '../../core/models';
import { currency, currencyCompact, number, years } from '../../shared/util/format.util';
import { liabilityOptionLabel, pickDefaultCatalogId } from '../../shared/util/catalog.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { MetricCard } from '../../shared/components/metric-card/metric-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { Loading } from '../../shared/components/loading/loading';
import { BarChart } from '../../shared/components/charts/bar-chart';
import { BarDatum } from '../../shared/components/charts/chart.models';

@Component({
  selector: 'app-immunization',
  imports: [
    FormsModule,
    MatIconModule,
    MatFormFieldModule,
    MatSelectModule,
    PageHeader,
    Explainer,
    SectionCard,
    MetricCard,
    EmptyState,
    Loading,
    BarChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './immunization.html',
  styleUrl: './immunization.scss',
})
export class Immunization {
  private readonly service = inject(OptimizationService);
  private readonly catalog = inject(CatalogService);
  private readonly notify = inject(NotificationService);

  protected readonly fmt = currency;
  protected readonly fmtCompact = currencyCompact;
  protected readonly num = number;
  protected readonly yrs = years;
  protected readonly liabilityLabel = (l: Liability) => liabilityOptionLabel(l, this.fmt);

  protected readonly portfolios = signal<Portfolio[]>([]);
  protected readonly liabilities = signal<Liability[]>([]);
  protected readonly assumptions = signal<Assumption[]>([]);
  protected readonly portfolioId = signal<number | null>(null);
  protected readonly liabilityId = signal<number | null>(null);
  protected readonly assumptionId = signal<number | null>(null);
  protected readonly maxWeight = signal<number | null>(null); // percent

  protected readonly loadingCatalog = signal(true);
  protected readonly calculating = signal(false);
  protected readonly result = signal<ImmunizationResponse | null>(null);

  protected readonly ready = computed(
    () => this.portfolioId() != null && this.liabilityId() != null && this.assumptionId() != null,
  );

  /** Volatility reduction achieved by the reallocation (%, relative). */
  protected readonly volReductionPct = computed(() => {
    const r = this.result();
    if (!r || r.surplus_volatility_before === 0) return 0;
    return (1 - r.surplus_volatility_after / r.surplus_volatility_before) * 100;
  });

  protected readonly currentWeightBars = computed<BarDatum[]>(() =>
    (this.result()?.assets ?? []).map((a) => ({
      label: a.name,
      value: a.current_weight * 100,
      color: 'var(--alm-c2)',
    })),
  );

  protected readonly optimalWeightBars = computed<BarDatum[]>(() =>
    (this.result()?.assets ?? []).map((a) => ({
      label: a.name,
      value: a.optimal_weight * 100,
      color: 'var(--alm-c1)',
    })),
  );

  protected readonly pctFmt = (v: number) => `${number(v, 0)}%`;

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
          this.optimize();
        }
      },
      error: () => this.loadingCatalog.set(false),
    });
  }

  protected optimize(): void {
    if (!this.ready() || this.calculating()) {
      return;
    }
    this.calculating.set(true);
    const mw = this.maxWeight();
    this.service
      .immunize({
        portfolio_id: this.portfolioId()!,
        liability_cohort_id: this.liabilityId()!,
        assumption_set_id: this.assumptionId()!,
        max_weight: mw != null && mw > 0 ? mw / 100 : 1,
      })
      .subscribe({
        next: (res) => {
          this.result.set(res);
          this.calculating.set(false);
          if (!res.success) {
            this.notify.error(res.message || 'A imunização não convergiu.');
          }
        },
        error: (err) => {
          this.calculating.set(false);
          this.result.set(null);
          this.notify.error(extractApiError(err, 'Falha ao imunizar a carteira.'));
        },
      });
  }
}
