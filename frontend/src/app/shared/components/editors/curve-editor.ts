import { ChangeDetectionStrategy, Component, model } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';

import { CurvePoint } from '../../../core/models';

/**
 * Editable yield-curve editor. Rates are shown/edited as percentages for
 * usability and stored back as decimals (0.11 ⇄ 11).
 */
@Component({
  selector: 'alm-curve-editor',
  imports: [FormsModule, MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="cve">
      <div class="grid head">
        <span>Prazo (anos)</span>
        <span>Taxa spot (% a.a.)</span>
        <span></span>
      </div>
      <div class="body">
        @for (p of value(); track $index; let i = $index) {
          <div class="grid">
            <input
              type="number"
              step="0.5"
              min="0"
              [ngModel]="p.tenor"
              (ngModelChange)="update(i, 'tenor', $event)"
              aria-label="Prazo em anos"
            />
            <input
              type="number"
              step="0.25"
              [ngModel]="asPercent(p.rate)"
              (ngModelChange)="updateRate(i, $event)"
              aria-label="Taxa em percentual"
            />
            <button matIconButton type="button" (click)="remove(i)" aria-label="Remover ponto">
              <mat-icon>close</mat-icon>
            </button>
          </div>
        }
      </div>
      <div class="foot">
        <button matButton type="button" (click)="add()">
          <mat-icon>add</mat-icon> Adicionar ponto
        </button>
      </div>
    </div>
  `,
  styles: [
    `
      .cve {
        border: 1px solid var(--alm-border);
        border-radius: var(--alm-radius-sm);
        overflow: hidden;
      }
      .grid {
        display: grid;
        grid-template-columns: 1fr 1.3fr 40px;
        gap: 8px;
        align-items: center;
        padding: 4px 8px;
      }
      .head {
        background: var(--alm-surface-alt);
        font-size: 11.5px;
        font-weight: 600;
        color: var(--alm-text-secondary);
        text-transform: uppercase;
        letter-spacing: 0.02em;
        padding-top: 8px;
        padding-bottom: 8px;
      }
      .body {
        max-height: 260px;
        overflow-y: auto;
      }
      input {
        width: 100%;
        border: 1px solid var(--alm-border);
        border-radius: 6px;
        padding: 6px 8px;
        font: inherit;
        font-variant-numeric: tabular-nums;
        color: var(--alm-text);
        background: var(--alm-surface);
      }
      input:focus {
        outline: none;
        border-color: var(--alm-accent);
        box-shadow: 0 0 0 2px rgba(46, 111, 176, 0.15);
      }
      .foot {
        display: flex;
        padding: 6px 10px;
        border-top: 1px solid var(--alm-border);
        background: var(--alm-surface-alt);
      }
    `,
  ],
})
export class CurveEditor {
  readonly value = model.required<CurvePoint[]>();

  protected asPercent(rate: number): number {
    return Math.round(rate * 10000) / 100;
  }

  protected update(index: number, key: keyof CurvePoint, raw: unknown): void {
    const num = Number(raw);
    const next = this.value().map((p, i) =>
      i === index ? { ...p, [key]: Number.isFinite(num) ? num : 0 } : p,
    );
    this.value.set(next);
  }

  protected updateRate(index: number, raw: unknown): void {
    const pct = Number(raw);
    const rate = Number.isFinite(pct) ? pct / 100 : 0;
    const next = this.value().map((p, i) => (i === index ? { ...p, rate } : p));
    this.value.set(next);
  }

  protected add(): void {
    const last = this.value().at(-1);
    const tenor = last ? last.tenor + 1 : 1;
    const rate = last ? last.rate : 0.1;
    this.value.set([...this.value(), { tenor, rate }]);
  }

  protected remove(index: number): void {
    this.value.set(this.value().filter((_, i) => i !== index));
  }
}
