import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  effect,
  input,
  output,
  viewChild,
} from '@angular/core';
import { Icon } from './icon';

/**
 * Модальное окно на нативном <dialog>: фокус внутри, Esc закрывает,
 * фон недоступен для клавиатуры и скринридера.
 */
@Component({
  selector: 'app-dialog',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <dialog #dlg class="dlg" [attr.aria-labelledby]="'dlg-' + uid" (close)="closed.emit()"
            (click)="onBackdrop($event)">
      <div class="dlg__box">
        <header class="dlg__head">
          <h2 class="dlg__title" [id]="'dlg-' + uid">{{ title() }}</h2>
          <button type="button" class="dlg__x" (click)="close()" aria-label="Закрыть">
            <app-icon name="close" />
          </button>
        </header>
        <div class="dlg__body"><ng-content /></div>
      </div>
    </dialog>
  `,
  styles: `
    .dlg { padding: 0; border: 0; border-radius: 12px; width: min(520px, calc(100vw - 24px));
      max-height: calc(100dvh - 24px); box-shadow: 0 20px 50px rgba(17,24,39,.25); color: inherit; }
    .dlg::backdrop { background: rgba(17, 24, 39, 0.45); }
    .dlg__box { display: grid; }
    .dlg__head { display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 14px 16px; border-bottom: 1px solid var(--c-border); }
    .dlg__title { margin: 0; font-size: 15px; font-weight: 700; }
    .dlg__x { display: grid; place-items: center; width: 32px; height: 32px; border: 0;
      border-radius: 6px; background: none; cursor: pointer; color: var(--c-muted); }
    .dlg__x:hover, .dlg__x:focus-visible { background: var(--c-neutral-soft); outline: none; }
    .dlg__body { padding: 16px; overflow: auto; }
  `,
})
export class Dialog {
  private static next = 0;
  protected readonly uid = ++Dialog.next;
  readonly title = input.required<string>();
  readonly open = input(false);
  readonly closed = output<void>();
  private readonly dlg = viewChild.required<ElementRef<HTMLDialogElement>>('dlg');

  constructor() {
    effect(() => {
      const el = this.dlg().nativeElement;
      if (this.open() && !el.open) el.showModal?.();
      if (!this.open() && el.open) el.close();
    });
  }

  close(): void {
    this.dlg().nativeElement.close();
  }

  protected onBackdrop(event: MouseEvent): void {
    if (event.target === this.dlg().nativeElement) this.close();
  }
}
