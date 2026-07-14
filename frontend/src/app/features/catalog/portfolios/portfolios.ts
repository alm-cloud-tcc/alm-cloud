import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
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
import {
  InstrumentIn,
  InstrumentOut,
  Market,
  Portfolio,
  PortfolioIn,
  Security,
} from '../../../core/models';
import { currency, number } from '../../../shared/util/format.util';
import { PageHeader } from '../../../shared/components/page-header/page-header';
import { Explainer } from '../../../shared/components/explainer/explainer';
import { SectionCard } from '../../../shared/components/section-card/section-card';
import { EmptyState } from '../../../shared/components/empty-state/empty-state';
import { Loading } from '../../../shared/components/loading/loading';

interface SelectedAsset {
  security: Security;
  quantity: number;
}

@Component({
  selector: 'app-portfolios',
  imports: [
    FormsModule,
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
    EmptyState,
    Loading,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './portfolios.html',
  styleUrl: './portfolios.scss',
})
export class Portfolios {
  private readonly catalog = inject(CatalogService);
  private readonly market = inject(MarketDataService);
  private readonly auth = inject(AuthService);
  private readonly notify = inject(NotificationService);
  private readonly fb = inject(FormBuilder);

  protected readonly portfolios = signal<Portfolio[]>([]);
  protected readonly loading = signal(true);
  protected readonly saving = signal(false);
  protected readonly showForm = signal(false);
  protected readonly expanded = signal<number | null>(null);
  /** Id of the portfolio being edited, or null when creating a new one. */
  protected readonly editingId = signal<number | null>(null);

  protected readonly canWrite = computed(() => this.auth.hasAtLeast('analyst'));
  protected readonly canDelete = computed(() => this.auth.hasAtLeast('risk_manager'));

  // Real-asset search state
  protected readonly activeMarket = signal<Market>('tesouro');
  protected readonly tesouroSecurities = signal<Security[]>([]);
  protected readonly loadingTesouro = signal(false);
  protected readonly b3Query = signal('');
  protected readonly b3Results = signal<Security[]>([]);
  protected readonly searchingB3 = signal(false);
  protected readonly selected = signal<SelectedAsset[]>([]);

  protected readonly form = this.fb.nonNullable.group({
    name: ['', Validators.required],
    description: [''],
  });

  protected readonly fmt = currency;
  protected readonly num = number;

  constructor() {
    this.load();
  }

  protected load(): void {
    this.loading.set(true);
    this.catalog.listPortfolios().subscribe({
      next: (list) => {
        this.portfolios.set(list);
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  protected totalMarketValue(p: Portfolio): number {
    return p.instruments.reduce((acc, i) => acc + i.face_value * i.quantity, 0);
  }

  protected instrumentValue(inst: InstrumentOut): number {
    return inst.face_value * inst.quantity;
  }

  /** Market value held in a given asset class ('renda_fixa' | 'renda_variavel'). */
  private valueByClass(p: Portfolio, klass: string): number {
    return p.instruments
      .filter((i) => (i.market === 'b3_equity' ? 'renda_variavel' : 'renda_fixa') === klass)
      .reduce((acc, i) => acc + i.face_value * i.quantity, 0);
  }

  protected fixedIncomeValue(p: Portfolio): number {
    return this.valueByClass(p, 'renda_fixa');
  }

  protected equityValue(p: Portfolio): number {
    return this.valueByClass(p, 'renda_variavel');
  }

  /** Fixed-income share of total market value, as a 0–100 percentage. */
  protected fixedIncomeShare(p: Portfolio): number {
    const total = this.totalMarketValue(p);
    return total > 0 ? (this.fixedIncomeValue(p) / total) * 100 : 0;
  }

  protected countByMarket(p: Portfolio, market: Market): number {
    return p.instruments.filter((i) => i.market === market).length;
  }

  protected toggleExpand(id: number): void {
    this.expanded.update((cur) => (cur === id ? null : id));
  }

  protected toggleForm(): void {
    if (this.showForm()) {
      this.closeForm();
      return;
    }
    this.showForm.set(true);
    if (!this.tesouroSecurities().length) {
      this.loadTesouro();
    }
  }

  private closeForm(): void {
    this.showForm.set(false);
    this.resetForm();
  }

  /** Reconstruct an editable selection from a saved portfolio's instruments. */
  protected edit(p: Portfolio): void {
    this.editingId.set(p.id);
    this.form.reset({ name: p.name, description: p.description ?? '' });
    this.selected.set(p.instruments.map((inst) => this.instrumentToSelected(inst)));
    this.showForm.set(true);
    if (!this.tesouroSecurities().length) {
      this.loadTesouro();
    }
    if (typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  private instrumentToSelected(inst: InstrumentOut): SelectedAsset {
    return {
      security: {
        market: inst.market,
        ticker: inst.ticker ?? '',
        name: inst.name,
        instrument_type: inst.instrument_type,
        unit_price: inst.face_value,
        coupon_rate: inst.coupon_rate,
        maturity_years: inst.maturity_years,
        frequency: inst.frequency,
        annual_rate: null,
        currency: 'BRL',
      },
      quantity: inst.quantity,
    };
  }

  protected setMarket(m: Market): void {
    this.activeMarket.set(m);
    if (m === 'tesouro' && !this.tesouroSecurities().length) {
      this.loadTesouro();
    }
  }

  private loadTesouro(): void {
    this.loadingTesouro.set(true);
    this.market.listTesouro().subscribe({
      next: (list) => {
        this.tesouroSecurities.set(list);
        this.loadingTesouro.set(false);
      },
      error: (err) => {
        this.loadingTesouro.set(false);
        this.notify.error(extractApiError(err, 'Não foi possível consultar o Tesouro Direto.'));
      },
    });
  }

  protected searchB3(): void {
    const q = this.b3Query().trim();
    if (!q || this.searchingB3()) {
      return;
    }
    this.searchingB3.set(true);
    this.market.searchB3(q).subscribe({
      next: (list) => {
        this.b3Results.set(list);
        this.searchingB3.set(false);
      },
      error: (err) => {
        this.searchingB3.set(false);
        this.notify.error(extractApiError(err, 'Não foi possível buscar ações na B3.'));
      },
    });
  }

  protected isSelected(sec: Security): boolean {
    return this.selected().some((s) => s.security.ticker === sec.ticker && s.security.market === sec.market);
  }

  protected add(sec: Security): void {
    if (this.isSelected(sec)) {
      return;
    }
    const quantity = sec.market === 'b3_equity' ? 100 : 1;
    this.selected.update((cur) => [...cur, { security: sec, quantity }]);
  }

  protected removeSelected(index: number): void {
    this.selected.update((cur) => cur.filter((_, i) => i !== index));
  }

  protected setQuantity(index: number, value: unknown): void {
    const qty = Math.max(Number(value) || 0, 0);
    this.selected.update((cur) => cur.map((s, i) => (i === index ? { ...s, quantity: qty } : s)));
  }

  protected submit(): void {
    if (this.form.invalid || this.saving()) {
      this.form.markAllAsTouched();
      return;
    }
    if (!this.selected().length) {
      this.notify.error('Adicione ao menos um ativo à carteira.');
      return;
    }
    this.saving.set(true);
    const raw = this.form.getRawValue();
    const instruments: InstrumentIn[] = this.selected().map(({ security, quantity }) => {
      const isEquity = security.market === 'b3_equity';
      return {
        name: security.name,
        instrument_type: security.instrument_type,
        asset_class: isEquity ? 'renda_variavel' : 'renda_fixa',
        market: security.market,
        ticker: security.ticker,
        // Bonds: normalised par (1000) priced off the curve. Equities: snapshot unit price.
        face_value: isEquity ? security.unit_price : 1000,
        coupon_rate: security.coupon_rate,
        maturity_years: security.maturity_years,
        frequency: security.frequency || 1,
        quantity,
      };
    });
    const payload: PortfolioIn = {
      name: raw.name,
      description: raw.description || null,
      instruments,
    };
    const editingId = this.editingId();
    const request$ = editingId
      ? this.catalog.updatePortfolio(editingId, payload)
      : this.catalog.createPortfolio(payload);
    request$.subscribe({
      next: () => {
        this.saving.set(false);
        this.notify.success(editingId ? 'Carteira atualizada.' : 'Carteira criada com sucesso.');
        this.closeForm();
        this.load();
      },
      error: (err) => {
        this.saving.set(false);
        const fallback = editingId
          ? 'Não foi possível atualizar a carteira.'
          : 'Não foi possível criar a carteira.';
        this.notify.error(extractApiError(err, fallback));
      },
    });
  }

  protected delete(p: Portfolio): void {
    if (!confirm(`Excluir a carteira "${p.name}"? Esta ação não pode ser desfeita.`)) {
      return;
    }
    this.catalog.deletePortfolio(p.id).subscribe({
      next: () => {
        this.notify.success('Carteira excluída.');
        this.load();
      },
      error: (err) => this.notify.error(extractApiError(err, 'Não foi possível excluir.')),
    });
  }

  protected instrumentTypeLabel(type: string): string {
    switch (type) {
      case 'equity_spot':
        return 'Ação (B3)';
      case 'zero_coupon_bond':
        return 'Prefixado (zero cupom)';
      case 'inflation_linked_bond':
        return 'Indexado à inflação (NTN-B)';
      default:
        return 'Cupom fixo';
    }
  }

  private resetForm(): void {
    this.form.reset({ name: '', description: '' });
    this.selected.set([]);
    this.b3Query.set('');
    this.b3Results.set([]);
    this.activeMarket.set('tesouro');
    this.editingId.set(null);
  }
}
