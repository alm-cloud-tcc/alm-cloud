import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTooltipModule } from '@angular/material/tooltip';

import { CatalogService } from '../../../core/services/catalog.service';
import { MarketDataService } from '../../../core/services/market-data.service';
import { AuthService } from '../../../core/services/auth.service';
import { NotificationService } from '../../../core/services/notification.service';
import { extractApiError } from '../../../core/interceptors/error.interceptor';
import { Assumption, AssumptionIn, CurvePoint } from '../../../core/models';
import { percent } from '../../../shared/util/format.util';
import { PageHeader } from '../../../shared/components/page-header/page-header';
import { Explainer } from '../../../shared/components/explainer/explainer';
import { SectionCard } from '../../../shared/components/section-card/section-card';
import { MetricCard } from '../../../shared/components/metric-card/metric-card';
import { EmptyState } from '../../../shared/components/empty-state/empty-state';
import { Loading } from '../../../shared/components/loading/loading';
import { CurveEditor } from '../../../shared/components/editors/curve-editor';
import { LineChart } from '../../../shared/components/charts/line-chart';
import { LineSeries } from '../../../shared/components/charts/chart.models';

/** Starting template for manually entering a new nominal curve (editable by the user). */
const DEFAULT_CURVE: CurvePoint[] = [
  { tenor: 0.5, rate: 0.1075 },
  { tenor: 1, rate: 0.11 },
  { tenor: 2, rate: 0.1125 },
  { tenor: 3, rate: 0.115 },
  { tenor: 5, rate: 0.1175 },
  { tenor: 10, rate: 0.12 },
  { tenor: 20, rate: 0.1225 },
  { tenor: 30, rate: 0.125 },
];

/** Term premium (in percentage points) added to SELIC to generate a nominal curve. */
const TERM_PREMIUM_PP: Record<number, number> = {
  0.5: -0.2,
  1: 0.0,
  2: 0.3,
  3: 0.6,
  5: 1.0,
  10: 1.5,
  20: 1.75,
  30: 2.0,
};

const REFERENCE_TENOR = 5; // year used for the Fisher real-rate hint

@Component({
  selector: 'app-assumptions',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatIconModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressSpinnerModule,
    MatTooltipModule,
    PageHeader,
    Explainer,
    SectionCard,
    MetricCard,
    EmptyState,
    Loading,
    CurveEditor,
    LineChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './assumptions.html',
  styleUrl: './assumptions.scss',
})
export class Assumptions {
  private readonly catalog = inject(CatalogService);
  private readonly market = inject(MarketDataService);
  private readonly auth = inject(AuthService);
  private readonly notify = inject(NotificationService);
  private readonly fb = inject(FormBuilder);

  protected readonly assumptions = signal<Assumption[]>([]);
  protected readonly loading = signal(true);
  protected readonly saving = signal(false);
  protected readonly importingBacen = signal(false);
  protected readonly showForm = signal(false);
  protected readonly expanded = signal<number | null>(null);
  /** Set when saving a new version derived from an existing set. */
  protected readonly editingFrom = signal<Assumption | null>(null);

  protected readonly canWrite = computed(() => this.auth.hasAtLeast('risk_manager'));
  protected readonly canDelete = computed(() => this.auth.hasAtLeast('risk_manager'));
  protected readonly curve = signal<CurvePoint[]>(DEFAULT_CURVE.map((p) => ({ ...p })));

  protected readonly pct = percent;
  protected readonly rateFmt = (v: number) => `${v.toFixed(1)}%`;
  protected readonly tenorFmt = (v: number) => `${v}a`;

  protected readonly form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    description: [''],
    selic_rate: [10.5],
    inflation_rate: [4],
  });

  private readonly values = toSignal(this.form.valueChanges, {
    initialValue: this.form.getRawValue(),
  });

  /** Live preview of the curve being edited in the form. */
  protected readonly curvePreview = computed<LineSeries[]>(() => [
    {
      name: 'Curva (% a.a.)',
      color: 'var(--alm-c1)',
      points: this.sortedCurve().map((p) => ({ x: p.tenor, y: p.rate * 100 })),
    },
  ]);

  /** Discount factor per tenor: DF(t) = (1 + z(t))^(-t). */
  protected readonly discountFactors = computed(() =>
    this.sortedCurve().map((p) => ({
      tenor: p.tenor,
      rate: p.rate,
      df: Math.pow(1 + p.rate, -p.tenor),
    })),
  );

  /** Implied real rate at the reference tenor via Fisher: (1+i)/(1+π) - 1. */
  protected readonly realRate = computed<number | null>(() => {
    const nominal = this.rateAtTenor(REFERENCE_TENOR);
    if (nominal == null) return null;
    const inflation = (Number(this.values().inflation_rate) || 0) / 100;
    return (1 + nominal) / (1 + inflation) - 1;
  });

  protected readonly referenceTenor = REFERENCE_TENOR;

  constructor() {
    this.load();
  }

  private sortedCurve(): CurvePoint[] {
    return [...this.curve()].sort((a, b) => a.tenor - b.tenor);
  }

  /** Linearly interpolated spot rate at ``target`` (flat outside the range). */
  private rateAtTenor(target: number): number | null {
    const pts = this.sortedCurve();
    if (!pts.length) return null;
    if (target <= pts[0].tenor) return pts[0].rate;
    if (target >= pts[pts.length - 1].tenor) return pts[pts.length - 1].rate;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i];
      const b = pts[i + 1];
      if (target >= a.tenor && target <= b.tenor) {
        const w = (target - a.tenor) / (b.tenor - a.tenor);
        return a.rate + w * (b.rate - a.rate);
      }
    }
    return pts[pts.length - 1].rate;
  }

  /** Build a nominal curve from the SELIC input plus a fixed term premium. */
  protected generateCurve(): void {
    const selic = (Number(this.form.getRawValue().selic_rate) || 0) / 100;
    const points: CurvePoint[] = Object.entries(TERM_PREMIUM_PP).map(([tenor, pp]) => ({
      tenor: Number(tenor),
      rate: Math.max(selic + pp / 100, 0.0001),
    }));
    points.sort((a, b) => a.tenor - b.tenor);
    this.curve.set(points);
    this.notify.info('Curva gerada a partir da SELIC. Ajuste os pontos conforme necessário.');
  }

  /** Fetch live SELIC/IPCA from Bacen SGS and populate the form for review. */
  protected importFromBacen(): void {
    if (this.importingBacen()) {
      return;
    }
    this.importingBacen.set(true);
    this.market.fetchBacenSnapshot().subscribe({
      next: (snapshot) => {
        this.importingBacen.set(false);
        const raw = this.form.getRawValue();
        this.form.patchValue({
          selic_rate: snapshot.selic_rate * 100,
          inflation_rate: snapshot.inflation_rate * 100,
          description:
            raw.description ||
            'Importado do Bacen SGS (SELIC série 432, IPCA série 433). Curva nominal derivada.',
        });
        this.curve.set(
          Object.entries(snapshot.curve)
            .map(([tenor, rate]) => ({ tenor: Number(tenor), rate }))
            .sort((a, b) => a.tenor - b.tenor),
        );
        this.notify.success('SELIC, IPCA e curva importados do Bacen. Revise e salve quando estiver pronto.');
      },
      error: (err) => {
        this.importingBacen.set(false);
        this.notify.error(extractApiError(err, 'Não foi possível consultar o Bacen (SGS).'));
      },
    });
  }

  protected load(): void {
    this.loading.set(true);
    this.catalog.listAssumptions().subscribe({
      next: (list) => {
        this.assumptions.set(list);
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  protected curveEntries(a: Assumption): { tenor: number; rate: number }[] {
    return Object.entries(a.curve)
      .map(([t, r]) => ({ tenor: Number(t), rate: r }))
      .sort((x, y) => x.tenor - y.tenor);
  }

  protected curveSeries(a: Assumption): LineSeries[] {
    return [
      {
        name: 'Curva de juros',
        color: 'var(--alm-c1)',
        points: this.curveEntries(a).map((e) => ({ x: e.tenor, y: e.rate * 100 })),
      },
    ];
  }

  protected toggleExpand(id: number): void {
    this.expanded.update((cur) => (cur === id ? null : id));
  }

  /** Short/long spot-rate span of a saved curve, for at-a-glance display. */
  protected rateSpan(a: Assumption): { min: number; max: number } | null {
    const entries = this.curveEntries(a);
    if (!entries.length) return null;
    const rates = entries.map((e) => e.rate);
    return { min: Math.min(...rates), max: Math.max(...rates) };
  }

  protected toggleForm(): void {
    if (this.showForm()) {
      this.closeForm();
      return;
    }
    this.showForm.set(true);
  }

  private closeForm(): void {
    this.showForm.set(false);
    this.resetForm();
  }

  private resetForm(): void {
    this.form.reset({ name: '', description: '', selic_rate: 10.5, inflation_rate: 4 });
    this.curve.set(DEFAULT_CURVE.map((p) => ({ ...p })));
    this.editingFrom.set(null);
  }

  /**
   * Load a saved set into the editor. Because assumption sets are versioned,
   * saving keeps the same name and creates a new version (preserving history).
   */
  protected edit(a: Assumption): void {
    this.editingFrom.set(a);
    this.form.reset({
      name: a.name,
      description: a.description ?? '',
      selic_rate: a.selic_rate != null ? a.selic_rate * 100 : 10.5,
      inflation_rate: a.inflation_rate != null ? a.inflation_rate * 100 : 4,
    });
    this.curve.set(this.curveEntries(a).map((e) => ({ tenor: e.tenor, rate: e.rate })));
    this.showForm.set(true);
    if (typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  protected delete(a: Assumption): void {
    if (
      !confirm(
        `Excluir "${a.name}" v${a.version}? Esta ação não pode ser desfeita e pode afetar a rastreabilidade de cálculos antigos.`,
      )
    ) {
      return;
    }
    this.catalog.deleteAssumption(a.id).subscribe({
      next: () => {
        this.notify.success('Conjunto de premissas excluído.');
        this.load();
      },
      error: (err) => this.notify.error(extractApiError(err, 'Não foi possível excluir.')),
    });
  }

  protected submit(): void {
    if (this.form.invalid || this.saving()) {
      this.form.markAllAsTouched();
      return;
    }
    if (this.curve().length < 1) {
      this.notify.error('Informe ao menos um ponto de curva.');
      return;
    }
    this.saving.set(true);
    const raw = this.form.getRawValue();
    const curveMap: Record<string, number> = {};
    for (const p of this.curve()) {
      curveMap[String(p.tenor)] = p.rate;
    }
    const payload: AssumptionIn = {
      name: raw.name,
      description: raw.description || null,
      curve: curveMap,
      selic_rate: raw.selic_rate != null ? Number(raw.selic_rate) / 100 : null,
      inflation_rate: raw.inflation_rate != null ? Number(raw.inflation_rate) / 100 : null,
    };
    this.catalog.createAssumption(payload).subscribe({
      next: (created) => {
        this.saving.set(false);
        this.notify.success(`Premissas "${created.name}" salvas (versão ${created.version}).`);
        this.closeForm();
        this.load();
      },
      error: (err) => {
        this.saving.set(false);
        this.notify.error(extractApiError(err, 'Não foi possível salvar as premissas.'));
      },
    });
  }
}
