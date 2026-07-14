import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

export type MetricTone = 'neutral' | 'positive' | 'negative' | 'accent';

/** A compact KPI tile: label, prominent value and an optional hint. */
@Component({
  selector: 'alm-metric-card',
  imports: [MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="metric alm-card" [class]="'tone-' + tone()">
      <div class="top">
        <span class="label">{{ label() }}</span>
        @if (icon()) {
          <mat-icon aria-hidden="true">{{ icon() }}</mat-icon>
        }
      </div>
      <div class="value mono">{{ value() }}</div>
      @if (hint()) {
        <div class="hint">{{ hint() }}</div>
      }
    </div>
  `,
  styles: [
    `
      .metric {
        padding: 16px 18px;
        display: flex;
        flex-direction: column;
        gap: 6px;
        min-height: 104px;
        border-left: 4px solid var(--alm-border-strong);
        justify-content: center;
      }
      .top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
      }
      .label {
        font-size: 12.5px;
        font-weight: 500;
        color: var(--alm-text-secondary);
        text-transform: uppercase;
        letter-spacing: 0.02em;
      }
      mat-icon {
        color: var(--alm-text-muted);
        font-size: 20px;
        width: 20px;
        height: 20px;
      }
      .value {
        font-size: 25px;
        font-weight: 600;
        line-height: 1.1;
        color: var(--alm-text);
      }
      .hint {
        font-size: 12.5px;
        color: var(--alm-text-muted);
      }
      .tone-positive {
        border-left-color: var(--alm-positive);
      }
      .tone-positive .value {
        color: var(--alm-positive);
      }
      .tone-negative {
        border-left-color: var(--alm-negative);
      }
      .tone-negative .value {
        color: var(--alm-negative);
      }
      .tone-accent {
        border-left-color: var(--alm-accent);
      }
    `,
  ],
})
export class MetricCard {
  readonly label = input.required<string>();
  readonly value = input.required<string>();
  readonly hint = input<string>();
  readonly icon = input<string>();
  readonly tone = input<MetricTone>('neutral');
}
