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
import { AuthService } from '../../../core/services/auth.service';
import { NotificationService } from '../../../core/services/notification.service';
import { extractApiError } from '../../../core/interceptors/error.interceptor';
import { Liability, LiabilityIn } from '../../../core/models';
import { currency, currencyCompact, number, percentPoints, years } from '../../../shared/util/format.util';
import {
  liabilityOptionLabel,
  normalizeLiabilityHorizon,
  pickDefaultCatalogId,
} from '../../../shared/util/catalog.util';
import { PageHeader } from '../../../shared/components/page-header/page-header';
import { Explainer } from '../../../shared/components/explainer/explainer';
import { SectionCard } from '../../../shared/components/section-card/section-card';
import { MetricCard } from '../../../shared/components/metric-card/metric-card';
import { EmptyState } from '../../../shared/components/empty-state/empty-state';
import { Loading } from '../../../shared/components/loading/loading';
import { LineChart } from '../../../shared/components/charts/line-chart';
import { LineSeries } from '../../../shared/components/charts/chart.models';

interface Projection {
  years: { year: number; amount: number; pv: number }[];
  count: number;
  annualPayment: number;
  totalNominal: number;
  totalPv: number;
  peak: number;
  peakYear: number;
  duration: number;
}

@Component({
  selector: 'app-liabilities',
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
    LineChart,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './liabilities.html',
  styleUrl: './liabilities.scss',
})
export class Liabilities {
  private readonly catalog = inject(CatalogService);
  private readonly auth = inject(AuthService);
  private readonly notify = inject(NotificationService);
  private readonly fb = inject(FormBuilder);

  protected readonly liabilities = signal<Liability[]>([]);
  protected readonly loading = signal(true);
  protected readonly saving = signal(false);
  protected readonly showForm = signal(false);
  /** Id of the cohort being edited, or null when creating a new one. */
  protected readonly editingId = signal<number | null>(null);

  protected readonly canWrite = computed(() => this.auth.hasAtLeast('analyst'));
  protected readonly canDelete = computed(() => this.auth.hasAtLeast('risk_manager'));

  protected readonly fmt = currency;
  protected readonly fmtCompact = currencyCompact;
  protected readonly num = number;
  protected readonly pct = percentPoints;
  protected readonly yrs = years;
  protected readonly liabilityLabel = (l: Liability) => liabilityOptionLabel(l, this.fmt);

  protected readonly form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    description: [''],
    participants: [25, [Validators.required, Validators.min(1)]],
    avg_benefit: [18_000, [Validators.required, Validators.min(0.01)]], // R$/ano por beneficiário
    start_year: [1, [Validators.required, Validators.min(0)]],
    end_year: [25, [Validators.required, Validators.min(1)]],
    growth_rate: [2, [Validators.min(0)]], // % a.a.
    // Preview-only assumptions (NOT persisted).
    inflation: [4, [Validators.min(0)]], // % a.a.
    discount_rate: [10, [Validators.min(0)]], // % a.a.
  });

  /** Live snapshot of the form for reactive (zoneless) recomputation. */
  private readonly values = toSignal(this.form.valueChanges, {
    initialValue: this.form.getRawValue(),
  });

  protected readonly projection = computed<Projection>(() => {
    const v = this.values();
    const participants = Math.max(Number(v.participants) || 0, 0);
    const avgBenefit = Math.max(Number(v.avg_benefit) || 0, 0);
    const annualPayment = participants * avgBenefit;
    const start = Math.round(Number(v.start_year) || 0);
    const end = Math.round(Number(v.end_year) || 0);
    const growth = (Number(v.growth_rate) || 0) / 100;
    const inflation = (Number(v.inflation) || 0) / 100;
    const discount = (Number(v.discount_rate) || 0) / 100;

    const empty: Projection = {
      years: [],
      count: 0,
      annualPayment,
      totalNominal: 0,
      totalPv: 0,
      peak: 0,
      peakYear: 0,
      duration: 0,
    };
    if (annualPayment <= 0 || end < start) {
      return empty;
    }

    // Mirror backend benefit_stream: nominal growth compounds growth and inflation.
    const nominalGrowth = (1 + growth) * (1 + inflation) - 1;
    const rows: { year: number; amount: number; pv: number }[] = [];
    let totalNominal = 0;
    let totalPv = 0;
    let weightedPv = 0;
    let peak = 0;
    let peakYear = start;
    let k = 0;
    for (let year = start; year <= end; year++, k++) {
      const amount = annualPayment * Math.pow(1 + nominalGrowth, k);
      const pv = amount / Math.pow(1 + discount, year);
      rows.push({ year, amount, pv });
      totalNominal += amount;
      totalPv += pv;
      weightedPv += year * pv;
      if (amount >= peak) {
        peak = amount;
        peakYear = year;
      }
    }
    return {
      years: rows,
      count: rows.length,
      annualPayment,
      totalNominal,
      totalPv,
      peak,
      peakYear,
      duration: totalPv > 0 ? weightedPv / totalPv : 0,
    };
  });

  protected readonly cashflowSeries = computed<LineSeries[]>(() => [
    {
      name: 'Benefício anual',
      color: 'var(--alm-c2)',
      points: this.projection().years.map((y) => ({ x: y.year, y: y.amount })),
    },
  ]);

  constructor() {
    this.load();
  }

  protected load(): void {
    this.loading.set(true);
    this.catalog.listLiabilities().subscribe({
      next: (list) => {
        this.liabilities.set(list);
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  /** Total nominal obligation of a saved growing annual benefit stream. */
  protected nominalTotal(l: Liability): number {
    const n = Math.round(l.end_year) - Math.round(l.start_year) + 1;
    let total = 0;
    for (let k = 0; k < n; k++) {
      total += l.annual_payment * Math.pow(1 + l.growth_rate, k);
    }
    return total;
  }

  protected payoutYears(l: Liability): number {
    return Math.round(l.end_year) - Math.round(l.start_year) + 1;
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
    this.form.reset({
      name: '',
      description: '',
      participants: 25,
      avg_benefit: 18_000,
      start_year: 1,
      end_year: 25,
      growth_rate: 2,
      inflation: 4,
      discount_rate: 10,
    });
    this.editingId.set(null);
  }

  /** Load a saved cohort into the calculator for editing. */
  protected edit(l: Liability): void {
    this.editingId.set(l.id);
    const participants = l.participants ?? 1;
    const avgBenefit =
      l.avg_benefit ?? (participants > 0 ? l.annual_payment / participants : l.annual_payment);
    this.form.reset({
      name: l.name,
      description: l.description ?? '',
      participants,
      avg_benefit: avgBenefit,
      start_year: l.start_year,
      end_year: l.end_year,
      growth_rate: l.growth_rate * 100,
      inflation: 4,
      discount_rate: 10,
    });
    this.showForm.set(true);
    if (typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  protected delete(l: Liability): void {
    if (!confirm(`Excluir a massa "${l.name}"? Esta ação não pode ser desfeita.`)) {
      return;
    }
    this.catalog.deleteLiability(l.id).subscribe({
      next: () => {
        this.notify.success('Massa de passivos excluída.');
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
    this.saving.set(true);
    const raw = this.form.getRawValue();
    const annualPayment = Number(raw.participants) * Number(raw.avg_benefit);
    const horizon = normalizeLiabilityHorizon(Number(raw.start_year), Number(raw.end_year));
    if (horizon.converted) {
      this.notify.info(
        'Anos convertidos de calendário para prazo relativo (1 = daqui a 1 ano). ' +
          'Use 1–40 nas análises, não 2026.',
      );
    }
    const payload: LiabilityIn = {
      name: raw.name,
      description: raw.description || null,
      participants: Number(raw.participants),
      avg_benefit: Number(raw.avg_benefit),
      annual_payment: annualPayment,
      start_year: horizon.start_year,
      end_year: horizon.end_year,
      growth_rate: Number(raw.growth_rate) / 100,
    };
    const editingId = this.editingId();
    const request$ = editingId
      ? this.catalog.updateLiability(editingId, payload)
      : this.catalog.createLiability(payload);
    request$.subscribe({
      next: () => {
        this.saving.set(false);
        this.notify.success(editingId ? 'Massa de passivos atualizada.' : 'Massa de passivos criada.');
        this.closeForm();
        this.load();
      },
      error: (err) => {
        this.saving.set(false);
        const fallback = editingId
          ? 'Não foi possível atualizar o passivo.'
          : 'Não foi possível criar o passivo.';
        this.notify.error(extractApiError(err, fallback));
      },
    });
  }
}
