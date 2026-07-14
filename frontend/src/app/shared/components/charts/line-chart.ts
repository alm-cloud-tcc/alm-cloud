import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { niceTicks, thinTicks } from './chart.util';
import { LineSeries } from './chart.models';

interface Geom {
  w: number;
  h: number;
  plot: { left: number; top: number; right: number; bottom: number };
  yTicks: { v: number; y: number; label: string }[];
  xTicks: { v: number; x: number; label: string }[];
  zeroY: number | null;
  series: { name: string; color: string; path: string; dots: { cx: number; cy: number }[] }[];
}

/**
 * Multi-series line chart rendered as inline SVG (no external chart library).
 * Used for parallel-shift and SELIC sensitivity curves.
 */
@Component({
  selector: 'alm-line-chart',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="chart">
      @if (series().length) {
        <div class="legend">
          @for (s of series(); track s.name) {
            <span class="item">
              <i class="swatch" [style.background]="s.color"></i>{{ s.name }}
            </span>
          }
        </div>
      }
      <svg
        [attr.viewBox]="'0 0 ' + geom().w + ' ' + geom().h"
        preserveAspectRatio="xMidYMid meet"
        role="img"
      >
        <!-- horizontal gridlines + y labels -->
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
        <!-- x labels -->
        @for (t of geom().xTicks; track t.v) {
          @if (t.label) {
            <text [attr.x]="t.x" [attr.y]="geom().h - geom().plot.bottom + 20" class="xlabel">
              {{ t.label }}
            </text>
          }
        }
        <!-- zero reference line -->
        @if (geom().zeroY !== null) {
          <line
            [attr.x1]="geom().plot.left"
            [attr.x2]="geom().w - geom().plot.right"
            [attr.y1]="geom().zeroY"
            [attr.y2]="geom().zeroY"
            class="zero"
          />
        }
        <!-- series -->
        @for (s of geom().series; track s.name) {
          <path [attr.d]="s.path" [attr.stroke]="s.color" class="line" />
          @for (d of s.dots; track $index) {
            <circle [attr.cx]="d.cx" [attr.cy]="d.cy" r="3.5" [attr.fill]="s.color" />
          }
        }
        <!-- axes -->
        <line
          [attr.x1]="geom().plot.left"
          [attr.x2]="geom().plot.left"
          [attr.y1]="geom().plot.top"
          [attr.y2]="geom().h - geom().plot.bottom"
          class="axis"
        />
        <line
          [attr.x1]="geom().plot.left"
          [attr.x2]="geom().w - geom().plot.right"
          [attr.y1]="geom().h - geom().plot.bottom"
          [attr.y2]="geom().h - geom().plot.bottom"
          class="axis"
        />
      </svg>
    </div>
  `,
  styles: [
    `
      .chart {
        width: 100%;
      }
      svg {
        width: 100%;
        height: auto;
        display: block;
        font-family: Roboto, sans-serif;
      }
      .legend {
        display: flex;
        flex-wrap: wrap;
        gap: 6px 18px;
        margin-bottom: 8px;
      }
      .item {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 12.5px;
        color: var(--alm-text-secondary);
      }
      .swatch {
        width: 12px;
        height: 12px;
        border-radius: 3px;
        display: inline-block;
      }
      .grid {
        stroke: #eef2f7;
        stroke-width: 1;
      }
      .zero {
        stroke: #9aa8b8;
        stroke-width: 1;
        stroke-dasharray: 4 3;
      }
      .axis {
        stroke: #c4d0de;
        stroke-width: 1;
      }
      .line {
        fill: none;
        stroke-width: 2.5;
        stroke-linejoin: round;
        stroke-linecap: round;
      }
      .ylabel {
        fill: var(--alm-text-muted);
        font-size: 11px;
        text-anchor: end;
      }
      .xlabel {
        fill: var(--alm-text-muted);
        font-size: 11px;
        text-anchor: middle;
      }
    `,
  ],
})
export class LineChart {
  readonly series = input.required<LineSeries[]>();
  readonly height = input<number>(300);
  readonly yFormat = input<(v: number) => string>((v) => `${v}`);
  readonly xFormat = input<(v: number) => string>((v) => `${v}`);
  /** Cap x-axis labels when the series has many points (e.g. year-by-year projections). */
  readonly maxXTicks = input<number | null>(null);
  readonly showXLabels = input<boolean>(true);

  protected readonly geom = computed<Geom>(() => {
    const w = 760;
    const h = this.height();
    const plot = { left: 70, top: 16, right: 22, bottom: 40 };
    const all = this.series().flatMap((s) => s.points);
    const xs = all.map((p) => p.x);
    const ys = all.map((p) => p.y);

    const xMin = xs.length ? Math.min(...xs) : 0;
    const xMax = xs.length ? Math.max(...xs) : 1;
    const yTickVals = niceTicks(ys.length ? Math.min(...ys) : 0, ys.length ? Math.max(...ys) : 1, 6);
    const yMin = yTickVals[0];
    const yMax = yTickVals[yTickVals.length - 1];

    const plotW = w - plot.left - plot.right;
    const plotH = h - plot.top - plot.bottom;
    const sx = (x: number) => plot.left + (xMax === xMin ? 0.5 : (x - xMin) / (xMax - xMin)) * plotW;
    const sy = (y: number) => plot.top + (yMax === yMin ? 0.5 : (yMax - y) / (yMax - yMin)) * plotH;

    const yTicks = yTickVals.map((v) => ({ v, y: sy(v), label: this.yFormat()(v) }));

    const uniqueXs = [...new Set(xs)].sort((a, b) => a - b);
    const maxXTicks = this.maxXTicks();
    const labeledXs =
      maxXTicks != null && uniqueXs.length > maxXTicks
        ? thinTicks(uniqueXs, maxXTicks)
        : uniqueXs;
    const xTicks = labeledXs.map((v) => ({
      v,
      x: sx(v),
      label: this.showXLabels() ? this.xFormat()(v) : '',
    }));

    const zeroY = yMin <= 0 && yMax >= 0 ? sy(0) : null;

    const series = this.series().map((s) => {
      const pts = [...s.points].sort((a, b) => a.x - b.x);
      const path = pts
        .map((p, i) => `${i === 0 ? 'M' : 'L'} ${sx(p.x).toFixed(2)} ${sy(p.y).toFixed(2)}`)
        .join(' ');
      const dots = pts.map((p) => ({ cx: sx(p.x), cy: sy(p.y) }));
      return { name: s.name, color: s.color, path, dots };
    });

    return { w, h, plot, yTicks, xTicks, zeroY, series };
  });
}
