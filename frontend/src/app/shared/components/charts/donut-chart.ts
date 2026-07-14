import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { DonutSlice } from './chart.models';

interface Ring {
  color: string;
  dash: string;
  offset: number;
}

/**
 * Donut chart rendered with the stroke-dasharray technique (robust for a full
 * circle, unlike arc paths). Used to visualise Markowitz allocation weights.
 */
@Component({
  selector: 'alm-donut-chart',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="donut">
      <svg viewBox="0 0 160 160" role="img">
        <g transform="rotate(-90 80 80)">
          <circle cx="80" cy="80" r="60" class="track" />
          @for (r of rings(); track $index) {
            <circle
              cx="80"
              cy="80"
              r="60"
              class="seg"
              [attr.stroke]="r.color"
              [attr.stroke-dasharray]="r.dash"
              [attr.stroke-dashoffset]="r.offset"
            />
          }
        </g>
        @if (centerLabel()) {
          <text x="80" y="76" class="c-value">{{ centerValue() }}</text>
          <text x="80" y="94" class="c-label">{{ centerLabel() }}</text>
        }
      </svg>
      <ul class="legend">
        @for (s of slices(); track s.label; let i = $index) {
          <li>
            <i class="swatch" [style.background]="s.color"></i>
            <span class="name">{{ s.label }}</span>
            <span class="pct mono">{{ pct(s.value) }}</span>
          </li>
        }
      </ul>
    </div>
  `,
  styles: [
    `
      .donut {
        display: flex;
        align-items: center;
        gap: 24px;
        flex-wrap: wrap;
      }
      svg {
        width: 168px;
        height: 168px;
        flex-shrink: 0;
      }
      .track {
        fill: none;
        stroke: #eef2f7;
        stroke-width: 24;
      }
      .seg {
        fill: none;
        stroke-width: 24;
        transition: stroke-dasharray 0.3s ease;
      }
      .c-value {
        text-anchor: middle;
        font-size: 18px;
        font-weight: 700;
        fill: var(--alm-text);
      }
      .c-label {
        text-anchor: middle;
        font-size: 9px;
        fill: var(--alm-text-muted);
        text-transform: uppercase;
        letter-spacing: 0.04em;
      }
      .legend {
        list-style: none;
        margin: 0;
        padding: 0;
        display: flex;
        flex-direction: column;
        gap: 8px;
        min-width: 180px;
      }
      li {
        display: flex;
        align-items: center;
        gap: 10px;
        font-size: 13.5px;
      }
      .swatch {
        width: 12px;
        height: 12px;
        border-radius: 3px;
        flex-shrink: 0;
      }
      .name {
        color: var(--alm-text-secondary);
        flex: 1;
      }
      .pct {
        font-weight: 600;
        color: var(--alm-text);
      }
    `,
  ],
})
export class DonutChart {
  readonly slices = input.required<DonutSlice[]>();
  readonly centerLabel = input<string>();
  readonly centerValue = input<string>();

  private readonly circumference = 2 * Math.PI * 60;

  protected readonly total = computed(() =>
    this.slices().reduce((acc, s) => acc + Math.max(0, s.value), 0),
  );

  protected readonly rings = computed<Ring[]>(() => {
    const total = this.total() || 1;
    let cumulative = 0;
    return this.slices().map((s) => {
      const frac = Math.max(0, s.value) / total;
      const len = frac * this.circumference;
      const offset = -cumulative * this.circumference;
      cumulative += frac;
      return {
        color: s.color,
        dash: `${len} ${this.circumference - len}`,
        offset,
      };
    });
  });

  protected pct(value: number): string {
    const total = this.total() || 1;
    return `${((value / total) * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`;
  }
}
