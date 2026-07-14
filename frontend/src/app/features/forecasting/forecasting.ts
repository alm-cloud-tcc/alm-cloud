import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';

import { extractApiError } from '../../core/interceptors/error.interceptor';
import {
  FeatureRankRow,
  ForecastMetricRow,
  ForecastResults,
  ForecastStatus,
  LatestForecastRow,
} from '../../core/models';
import { AuthService } from '../../core/services/auth.service';
import { ForecastingService } from '../../core/services/forecasting.service';
import { NotificationService } from '../../core/services/notification.service';
import { BarChart } from '../../shared/components/charts/bar-chart';
import { BarDatum } from '../../shared/components/charts/chart.models';
import { Explainer } from '../../shared/components/explainer/explainer';
import { Loading } from '../../shared/components/loading/loading';
import { MetricCard } from '../../shared/components/metric-card/metric-card';
import { PageHeader } from '../../shared/components/page-header/page-header';
import { SectionCard } from '../../shared/components/section-card/section-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { number, percent, percentPoints } from '../../shared/util/format.util';

const NAIVE = 'Ingênuo (passeio aleatório)';

/** Short label for compact chart axes. */
const SHORT: Record<string, string> = {
  [NAIVE]: 'Ingênuo',
  'Regressão Linear': 'Linear',
  ARIMA: 'ARIMA',
  VAR: 'VAR',
  'Random Forest': 'RF',
  XGBoost: 'XGBoost',
  'Rede Neural (MLP)': 'MLP',
  LSTM: 'LSTM',
};

@Component({
  selector: 'app-forecasting',
  imports: [
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    PageHeader,
    Explainer,
    SectionCard,
    MetricCard,
    BarChart,
    Loading,
    EmptyState,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './forecasting.html',
  styleUrl: './forecasting.scss',
})
export class Forecasting {
  private readonly service = inject(ForecastingService);
  private readonly notify = inject(NotificationService);
  private readonly auth = inject(AuthService);

  protected readonly num = number;
  protected readonly pct = percent;
  protected readonly pctPoints = percentPoints;

  protected readonly loading = signal(true);
  protected readonly results = signal<ForecastResults | null>(null);
  protected readonly status = signal<ForecastStatus | null>(null);
  protected readonly horizon = signal(1);
  protected readonly forecastModel = signal('XGBoost');

  protected readonly canRegenerate = this.auth.hasAtLeast('admin');
  protected readonly running = computed(() => this.status()?.state === 'running');

  protected readonly horizons = computed(() => this.results()?.horizons ?? []);
  protected readonly models = computed(() => {
    const res = this.results();
    if (!res) return [];
    return [...new Set(res.aggregate.map((r) => r.model))];
  });

  protected readonly metrics = computed<ForecastMetricRow[]>(() => {
    const res = this.results();
    if (!res) return [];
    return res.aggregate
      .filter((r) => r.horizon === this.horizon())
      .slice()
      .sort((a, b) => a.rmse - b.rmse);
  });

  protected readonly naiveRmse = computed(() => {
    const row = this.metrics().find((r) => r.model === NAIVE);
    return row?.rmse ?? null;
  });

  protected readonly bestModel = computed(() => this.metrics()[0]?.model ?? '-');

  protected readonly rmseBars = computed<BarDatum[]>(() =>
    this.metrics().map((r) => ({ label: SHORT[r.model] ?? r.model, value: r.rmse })),
  );

  protected readonly ranking = computed(() => {
    const res = this.results();
    if (!res) return [];
    const rows = res.feature_ranking
      .filter((r) => r.horizon === this.horizon())
      .slice()
      .sort((a, b) => b.mean_abs_shap - a.mean_abs_shap);
    const max = Math.max(...rows.map((r) => r.mean_abs_shap), 1e-12);
    return rows.map((r) => ({ ...r, width: (r.mean_abs_shap / max) * 100 }));
  });

  protected readonly selection = computed(() => {
    const res = this.results();
    if (!res) return [];
    return (res.feature_selection ?? [])
      .filter((r) => r.horizon === this.horizon())
      .slice()
      .sort((a, b) => b.rf_importance - a.rf_importance);
  });

  protected readonly sensitivity = computed(() => {
    const res = this.results();
    if (!res) return [];
    const rows = (res.sensitivity ?? [])
      .filter((r) => r.horizon === this.horizon())
      .slice()
      .sort((a, b) => b.sensitivity_range - a.sensitivity_range);
    const max = Math.max(...rows.map((r) => r.sensitivity_range), 1e-12);
    return rows.map((r) => ({ ...r, width: (r.sensitivity_range / max) * 100 }));
  });

  protected readonly forecast = computed<LatestForecastRow[]>(() => {
    const res = this.results();
    if (!res) return [];
    return res.latest_forecast
      .filter((r) => r.horizon === this.horizon() && r.model === this.forecastModel())
      .slice()
      .sort((a, b) => b.predicted_return - a.predicted_return);
  });

  protected readonly rmseFormat = (v: number) => number(v, 4);

  constructor() {
    this.reload();
    this.service.status().subscribe({ next: (s) => this.status.set(s), error: () => {} });
  }

  protected setHorizon(h: number): void {
    this.horizon.set(h);
  }

  private reload(): void {
    this.loading.set(true);
    this.service.results().subscribe({
      next: (res) => {
        this.results.set(res);
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        if (err?.status !== 404) {
          this.notify.error(extractApiError(err, 'Falha ao carregar os resultados.'));
        }
      },
    });
  }

  // Up to ~15 min of polling (225 * 4s), a hard ceiling so the UI never hangs.
  private static readonly MAX_POLLS = 225;
  private polls = 0;

  protected regenerate(): void {
    if (this.running()) return;
    this.service.regenerate().subscribe({
      next: (s) => {
        this.status.set(s);
        this.polls = 0;
        this.notify.info('Geração iniciada. Isso pode levar alguns minutos.');
        this.poll();
      },
      error: (err) => this.notify.error(extractApiError(err, 'Não foi possível iniciar a geração.')),
    });
  }

  /** Poll the regeneration status until it settles, then reload the results. */
  private poll(): void {
    if (this.polls++ >= Forecasting.MAX_POLLS) {
      this.status.set({ state: 'stale' });
      this.notify.error('A geração está demorando mais que o esperado. Verifique no servidor.');
      return;
    }
    setTimeout(() => {
      this.service.status().subscribe({
        next: (s) => {
          this.status.set(s);
          switch (s.state) {
            case 'running':
              this.poll();
              break;
            case 'done':
              this.notify.success('Nova versão gerada.');
              this.reload();
              break;
            case 'failed':
              this.notify.error('A geração falhou. Verifique o log do servidor.');
              break;
            case 'stale':
              this.notify.error('A geração expirou sem concluir.');
              break;
            default:
              break; // idle | unknown: stop quietly
          }
        },
        error: () => this.poll(),
      });
    }, 4000);
  }
}
