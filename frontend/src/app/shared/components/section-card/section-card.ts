import { ChangeDetectionStrategy, Component, input } from '@angular/core';

/**
 * A titled content card. Project actions into the header with
 * `<button actions>` and the body as default content.
 */
@Component({
  selector: 'alm-section-card',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="sc alm-card">
      <div class="sc-head">
        <div class="sc-titles">
          <h2>{{ title() }}</h2>
          @if (subtitle()) {
            <p>{{ subtitle() }}</p>
          }
        </div>
        <div class="sc-actions">
          <ng-content select="[actions]"></ng-content>
        </div>
      </div>
      <div class="sc-body">
        <ng-content></ng-content>
      </div>
    </section>
  `,
  styles: [
    `
      .sc {
        padding: 20px 22px;
        height: 100%;
      }
      .sc-head {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 16px;
      }
      h2 {
        font-size: 16px;
        font-weight: 600;
      }
      p {
        margin: 4px 0 0;
        font-size: 13px;
        color: var(--alm-text-secondary);
        max-width: 65ch;
      }
      .sc-actions {
        display: flex;
        gap: 8px;
        align-items: center;
        flex-shrink: 0;
      }
    `,
  ],
})
export class SectionCard {
  readonly title = input.required<string>();
  readonly subtitle = input<string>();
}
