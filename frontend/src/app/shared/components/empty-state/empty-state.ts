import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

/** Neutral placeholder shown when a list/result set is empty. */
@Component({
  selector: 'alm-empty-state',
  imports: [MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="empty">
      <mat-icon aria-hidden="true">{{ icon() }}</mat-icon>
      <p class="title">{{ title() }}</p>
      @if (hint()) {
        <p class="hint">{{ hint() }}</p>
      }
      <ng-content></ng-content>
    </div>
  `,
  styles: [
    `
      .empty {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        gap: 6px;
        padding: 40px 20px;
        color: var(--alm-text-secondary);
      }
      mat-icon {
        font-size: 40px;
        width: 40px;
        height: 40px;
        color: var(--alm-border-strong);
      }
      .title {
        margin: 8px 0 0;
        font-weight: 500;
        color: var(--alm-text);
      }
      .hint {
        margin: 0;
        font-size: 13px;
        max-width: 42ch;
      }
    `,
  ],
})
export class EmptyState {
  readonly title = input.required<string>();
  readonly hint = input<string>();
  readonly icon = input<string>('inbox');
}
