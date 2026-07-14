import { ChangeDetectionStrategy, Component, input } from '@angular/core';

/** Standard page title block with an optional epic badge and a right-side action slot. */
@Component({
  selector: 'alm-page-header',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="ph">
      <div class="ph-main">
        @if (epic()) {
          <span class="badge">{{ epic() }}</span>
        }
        <h1>{{ title() }}</h1>
        @if (subtitle()) {
          <p>{{ subtitle() }}</p>
        }
      </div>
      <div class="ph-actions">
        <ng-content></ng-content>
      </div>
    </header>
  `,
  styles: [
    `
      .ph {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
        margin-bottom: 20px;
      }
      .badge {
        display: inline-block;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.03em;
        text-transform: uppercase;
        color: var(--alm-accent-strong);
        background: #e8f0fa;
        border: 1px solid #d3e2f3;
        border-radius: 999px;
        padding: 3px 10px;
        margin-bottom: 8px;
      }
      h1 {
        font-size: 26px;
        line-height: 1.15;
      }
      p {
        margin: 6px 0 0;
        color: var(--alm-text-secondary);
        max-width: 70ch;
        font-size: 14px;
      }
      .ph-actions {
        display: flex;
        gap: 10px;
        align-items: center;
        flex-wrap: wrap;
      }
    `,
  ],
})
export class PageHeader {
  readonly title = input.required<string>();
  readonly subtitle = input<string>();
  readonly epic = input<string>();
}
