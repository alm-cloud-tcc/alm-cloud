import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

/** Centered spinner with an optional caption, for inline loading states. */
@Component({
  selector: 'alm-loading',
  imports: [MatProgressSpinnerModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="loading">
      <mat-progress-spinner mode="indeterminate" [diameter]="diameter()" />
      @if (label()) {
        <span>{{ label() }}</span>
      }
    </div>
  `,
  styles: [
    `
      .loading {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 12px;
        padding: 32px;
        color: var(--alm-text-secondary);
        font-size: 14px;
      }
    `,
  ],
})
export class Loading {
  readonly label = input<string>();
  readonly diameter = input<number>(40);
}
