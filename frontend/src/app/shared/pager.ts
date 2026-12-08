import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';

/** «Назад / Вперёд» для постраничных списков (по 20 строк). */
@Component({
  selector: 'app-pager',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (pages() > 1) {
      <nav class="pager" aria-label="Страницы">
        <span>Стр. {{ page() }} из {{ pages() }} · всего {{ count() }}</span>
        <button type="button" class="btn btn--outline btn--sm" [disabled]="page() <= 1"
                (click)="go.emit(page() - 1)">Назад</button>
        <button type="button" class="btn btn--outline btn--sm" [disabled]="page() >= pages()"
                (click)="go.emit(page() + 1)">Вперёд</button>
      </nav>
    }
  `,
})
export class Pager {
  readonly page = input(1);
  readonly count = input(0);
  readonly size = input(20);
  readonly go = output<number>();
  protected readonly pages = computed(() => Math.max(1, Math.ceil(this.count() / this.size())));
}
