import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { ScenarioService } from '../../core/services/scenario.service';
import { CatalogService } from '../../core/services/catalog.service';
import { NotificationService } from '../../core/services/notification.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';
import { Assumption, Liability, Portfolio, ScenarioResult, SelicRow } from '../../core/models';
import { currency, currencyCompact, number, rateShiftFromBps, years } from '../../shared/util/format.util';
import { liabilityOptionLabel, pickDefaultCatalogId } from '../../shared/util/catalog.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { Loading } from '../../shared/components/loading/loading';
import { LineChart } from '../../shared/components/charts/line-chart';
import { BarChart } from '../../shared/components/charts/bar-chart';
import { BarDatum, LineSeries } from '../../shared/components/charts/chart.models';

const SCENARIO_SHORT: Record<string, string> = {
  alta_juros: 'Alta de juros',
  steepener: 'Steepening',
  choque_inflacao: 'Choque inflação',
};

@Component({
  selector: 'app-scenarios',
  imports: [
    MatIconModule,
    MatFormFieldModule,
    MatSelectModule,
    MatProgressSpinnerModule,
    PageHeader,
    Explainer,
    SectionCard,
    EmptyState,
    Loading,
    LineChart,
    BarChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './scenarios.html',
  styleUrl: './scenarios.scss',
})
export class Scenarios {
  private readonly service = inject(ScenarioService);
  private readonly catalog = inject(CatalogService);
  private readonly notify = inject(NotificationService);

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
  protected readonly selic = signal<SelicRow[]>([]);
  protected readonly adverse = signal<ScenarioResult[]>([]);

  protected readonly ready = computed(
    () => this.portfolioId() != null && this.liabilityId() != null && this.assumptionId() != null,
  );

  protected readonly selicSeries = computed<LineSeries[]>(() => [
    {
      name: 'Saldo patrimonial',
      color: 'var(--alm-c3)',
      points: this.selic().map((r) => ({ x: r.delta_bps, y: r.surplus })),
    },
  ]);

  protected readonly adverseBars = computed<BarDatum[]>(() =>
    this.adverse().map((s) => ({
      label: SCENARIO_SHORT[s.key] ?? s.name,
      value: s.surplus_change,
    })),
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
    const query = {
      portfolio_id: this.portfolioId()!,
      liability_cohort_id: this.liabilityId()!,
      assumption_set_id: this.assumptionId()!,
    };
    forkJoin({
      selic: this.service.persistedSelic(query),
      adverse: this.service.persistedAdverse(query),
    }).subscribe({
      next: ({ selic, adverse }) => {
        this.selic.set(selic);
        this.adverse.set(adverse);
        this.calculating.set(false);
      },
      error: (err) => {
        this.calculating.set(false);
        this.notify.error(extractApiError(err, 'Falha ao avaliar os cenários.'));
      },
    });
  }
}
