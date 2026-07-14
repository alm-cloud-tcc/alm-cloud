import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { niceTicks } from './chart.util';
import { BarDatum } from './chart.models';

interface Geom {
  w: number;
  h: number;
  plot: { left: number; top: number; right: number; bottom: number };
  yTicks: { v: number; y: number; label: string }[];
  baseY: number;
  bars: {
    label: string;
    color: string;
    x: number;
    y: number;
    width: number;
    height: number;
    valueLabel: string;
    valueY: number;
    labelY: number;
  }[];
}

/**
 * Categorical bar chart (SVG). Bars are coloured by sign unless an explicit
 * colour is provided - used for adverse-scenario surplus changes.
 */
@Component({
  selector: 'alm-bar-chart',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <svg
      [attr.viewBox]="'0 0 ' + geom().w + ' ' + geom().h"
      preserveAspectRatio="xMidYMid meet"
      role="img"
    >
      @for (t of geom().yTicks; track t.v) {
        <line
          [attr.x1]="geom().plot.left"
          [attr.x2]="geom().w - geom().plot.right"
          [attr.y1]="t.y"
          [attr.y2]="t.y"
          class="grid"
        />
        <text [attr.x]="geom().plot.left - 8" [attr.y]="t.y + 4" class="ylabel">{{ t.label }}</text>
      }
      <line
        [attr.x1]="geom().plot.left"
        [attr.x2]="geom().w - geom().plot.right"
        [attr.y1]="geom().baseY"
        [attr.y2]="geom().baseY"
        class="axis"
      />
      @for (b of geom().bars; track b.label) {
        <rect
          [attr.x]="b.x"
          [attr.y]="b.y"
          [attr.width]="b.width"
          [attr.height]="b.height"
          [attr.fill]="b.color"
          rx="3"
        />
        <text [attr.x]="b.x + b.width / 2" [attr.y]="b.valueY" class="vlabel">
          {{ b.valueLabel }}
        </text>
        <text [attr.x]="b.x + b.width / 2" [attr.y]="b.labelY" class="clabel">{{ b.label }}</text>
      }
    </svg>
  `,
  styles: [
    `
      svg {
        width: 100%;
        height: auto;
        display: block;
        font-family: Roboto, sans-serif;
      }
      .grid {
        stroke: #eef2f7;
        stroke-width: 1;
      }
      .axis {
        stroke: #9aa8b8;
        stroke-width: 1;
      }
      .ylabel {
        fill: var(--alm-text-muted);
        font-size: 11px;
        text-anchor: end;
      }
      .vlabel {
        fill: var(--alm-text);
        font-size: 11px;
        font-weight: 600;
        text-anchor: middle;
      }
      .clabel {
        fill: var(--alm-text-secondary);
        font-size: 11px;
        text-anchor: middle;
      }
    `,
  ],
})
export class BarChart {
  readonly data = input.required<BarDatum[]>();
  readonly height = input<number>(300);
  readonly valueFormat = input<(v: number) => string>((v) => `${v}`);
  readonly positiveColor = input<string>('var(--alm-positive)');
  readonly negativeColor = input<string>('var(--alm-negative)');

  protected readonly geom = computed<Geom>(() => {
    const w = 760;
    const h = this.height();
    const plot = { left: 76, top: 24, right: 22, bottom: 44 };
    const data = this.data();
    const values = data.map((d) => d.value);

    const yTickVals = niceTicks(
      Math.min(0, ...(values.length ? values : [0])),
      Math.max(0, ...(values.length ? values : [1])),
      6,
    );
    const yMin = yTickVals[0];
    const yMax = yTickVals[yTickVals.length - 1];

    const plotW = w - plot.left - plot.right;
    const plotH = h - plot.top - plot.bottom;
    const sy = (v: number) => plot.top + (yMax === yMin ? 0.5 : (yMax - v) / (yMax - yMin)) * plotH;
    const baseY = sy(0);

    const yTicks = yTickVals.map((v) => ({ v, y: sy(v), label: this.valueFormat()(v) }));

    const n = Math.max(1, data.length);
    const slot = plotW / n;
    const barW = Math.min(80, slot * 0.55);

    const bars = data.map((d, i) => {
      const cx = plot.left + slot * (i + 0.5);
      const yVal = sy(d.value);
      const y = Math.min(yVal, baseY);
      const height = Math.abs(yVal - baseY);
      const color = d.color ?? (d.value >= 0 ? this.positiveColor() : this.negativeColor());
      return {
        label: d.label,
        color,
        x: cx - barW / 2,
        width: barW,
        y,
        height,
        valueLabel: this.valueFormat()(d.value),
        // place the value label just outside the bar end
        valueY: d.value >= 0 ? y - 6 : y + height + 14,
        labelY: h - plot.bottom + 24,
      };
    });

    return { w, h, plot, yTicks, baseY, bars };
  });
}
