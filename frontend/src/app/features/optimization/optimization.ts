import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';
import { FormsModule } from '@angular/forms';

import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { OptimizationService } from '../../core/services/optimization.service';
import { CatalogService } from '../../core/services/catalog.service';
import { NotificationService } from '../../core/services/notification.service';
import { extractApiError } from '../../core/interceptors/error.interceptor';
import { Portfolio, PortfolioOptimizationResponse } from '../../core/models';
import { number, percent } from '../../shared/util/format.util';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { Explainer } from '../../shared/components/explainer/explainer';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { Loading } from '../../shared/components/loading/loading';
import { DonutChart } from '../../shared/components/charts/donut-chart';
import { DonutSlice } from '../../shared/components/charts/chart.models';

const PALETTE = [
  'var(--alm-c1)',
  'var(--alm-c2)',
  'var(--alm-c3)',
  'var(--alm-c4)',
  'var(--alm-c6)',
  'var(--alm-c5)',
];

@Component({
  selector: 'app-optimization',
  imports: [
    FormsModule,
    MatButtonModule,
    MatIconModule,
    MatFormFieldModule,
    MatSelectModule,
    MatProgressSpinnerModule,
    PageHeader,
    Explainer,
    SectionCard,
    EmptyState,
    Loading,
    DonutChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './optimization.html',
  styleUrl: './optimization.scss',
})
export class Optimization {
  private readonly service = inject(OptimizationService);
  private readonly catalog = inject(CatalogService);
  private readonly notify = inject(NotificationService);

  protected readonly num = number;
  protected readonly pct = percent;

  // catalog + selection
  protected readonly portfolios = signal<Portfolio[]>([]);
  protected readonly portfolioId = signal<number | null>(null);

  // parameters
  protected readonly targetReturn = signal<number | null>(null); // percent
  protected readonly maxWeight = signal<number | null>(null); // percent

  protected readonly loadingCatalog = signal(true);
  protected readonly calculating = signal(false);
  protected readonly result = signal<PortfolioOptimizationResponse | null>(null);

  protected readonly ready = computed(() => this.portfolioId() != null);

  protected readonly selectedPortfolio = computed(
    () => this.portfolios().find((p) => p.id === this.portfolioId()) ?? null,
  );

  protected readonly instrumentSummary = computed(() => {
    const p = this.selectedPortfolio();
    if (!p) return '';
    const names = p.instruments.map((i) => i.name);
    return `${names.length} ativo(s): ${names.join(', ')}`;
  });

  protected readonly sourceLabel = computed(() => {
    const meta = this.result()?.source_metadata;
    return meta ? String(meta['return_source'] ?? '') : '';
  });

  protected readonly donutSlices = computed<DonutSlice[]>(() => {
    const res = this.result();
    if (!res) return [];
    return res.weights.map((w, i) => ({
      label: res.asset_names[i] ?? `Ativo ${i + 1}`,
      value: Math.max(0, w),
      color: PALETTE[i % PALETTE.length],
    }));
  });

  protected readonly weightRows = computed(() => {
    const res = this.result();
    if (!res) return [];
    return res.weights.map((w, i) => ({
      name: res.asset_names[i] ?? `Ativo ${i + 1}`,
      ticker: res.tickers[i] ?? '',
      weight: w,
      color: PALETTE[i % PALETTE.length],
    }));
  });

  protected readonly currentDonutSlices = computed<DonutSlice[]>(() => {
    const res = this.result();
    if (!res) return [];
    return (res.current_weights ?? []).map((w, i) => ({
      label: res.asset_names[i] ?? `Ativo ${i + 1}`,
      value: Math.max(0, w),
      color: PALETTE[i % PALETTE.length],
    }));
  });

  /** How much lower the optimal volatility is vs the current allocation. */
  protected readonly volReduction = computed(() => {
    const res = this.result();
    if (!res) return 0;
    return res.current_volatility - res.volatility;
  });

  protected readonly volReductionPctRel = computed(() => {
    const res = this.result();
    if (!res || !res.current_volatility) return 0;
    return (res.current_volatility - res.volatility) / res.current_volatility;
  });

  /** Per-asset rebalancing advice: current -> optimal weight and the action. */
  protected readonly suggestionRows = computed(() => {
    const res = this.result();
    if (!res) return [];
    return res.weights.map((opt, i) => {
      const cur = res.current_weights?.[i] ?? 0;
      const delta = opt - cur;
      const action: 'increase' | 'reduce' | 'keep' =
        delta > 0.005 ? 'increase' : delta < -0.005 ? 'reduce' : 'keep';
      return {
        name: res.asset_names[i] ?? `Ativo ${i + 1}`,
        ticker: res.tickers[i] ?? '',
        current: cur,
        optimal: opt,
        delta,
        action,
        color: PALETTE[i % PALETTE.length],
      };
    });
  });

  /** True when the current allocation is already essentially optimal. */
  protected readonly isBalanced = computed(() => {
    const rows = this.suggestionRows();
    return rows.length > 0 && rows.every((r) => r.action === 'keep');
  });

  constructor() {
    this.loadCatalog();
  }

  private loadCatalog(): void {
    this.loadingCatalog.set(true);
    forkJoin({ portfolios: this.catalog.listPortfolios() }).subscribe({
      next: ({ portfolios }) => {
        this.portfolios.set(portfolios);
        this.portfolioId.set(portfolios[0]?.id ?? null);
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
    this.service
      .markowitzPortfolio({
        portfolio_id: this.portfolioId()!,
        target_return: this.targetReturn() != null ? this.targetReturn()! / 100 : null,
        max_weight: this.maxWeight() != null ? this.maxWeight()! / 100 : 1,
      })
      .subscribe({
        next: (res) => {
          this.result.set(res);
          this.calculating.set(false);
          if (!res.success) {
            this.notify.info('Otimização concluída com aviso: ' + res.message);
          }
        },
        error: (err) => {
          this.calculating.set(false);
          this.notify.error(extractApiError(err, 'Falha na otimização.'));
        },
      });
  }
}
