import { ChangeDetectionStrategy, Component, input, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

/**
 * Collapsible explanatory panel: a friendly "understand this screen" box that
 * describes, in plain language, what an analysis/section is, how it is computed
 * and how to read the results. Content is projected so each screen supplies its
 * own copy.
 */
@Component({
  selector: 'alm-explainer',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatIconModule],
  template: `
    <section class="explainer" [class.open]="open()">
      <button type="button" class="head" (click)="toggle()" [attr.aria-expanded]="open()">
        <mat-icon class="lead">lightbulb</mat-icon>
        <span class="title">{{ title() }}</span>
        <mat-icon class="chev">{{ open() ? 'expand_less' : 'expand_more' }}</mat-icon>
      </button>
      @if (open()) {
        <div class="body">
          <ng-content></ng-content>
        </div>
      }
    </section>
  `,
  styles: [
    `
      .explainer {
        border: 1px solid var(--alm-border);
        border-radius: var(--alm-radius-sm);
        background: var(--alm-surface-alt);
        margin-bottom: 18px;
        overflow: hidden;
      }
      .head {
        display: flex;
        align-items: center;
        gap: 10px;
        width: 100%;
        padding: 12px 16px;
        background: transparent;
        border: 0;
        cursor: pointer;
        font: inherit;
        color: var(--alm-text);
        text-align: left;
      }
      .head .lead {
        color: var(--alm-accent);
      }
      .head .title {
        flex: 1;
        font-weight: 600;
        font-size: 14px;
      }
      .head .chev {
        color: var(--alm-text-muted);
      }
      .body {
        padding: 4px 16px 16px;
        font-size: 13.5px;
        color: var(--alm-text-secondary);
        line-height: 1.55;
      }
    `,
  ],
})
export class Explainer {
  readonly title = input<string>('Entenda esta análise');
  protected readonly open = signal(false);

  protected toggle(): void {
    this.open.update((v) => !v);
  }
}
