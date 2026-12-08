import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-toasts',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <!-- Живой регион существует всегда: скринридер гарантированно озвучит сообщение -->
    <div class="toast-region" aria-live="polite" aria-atomic="true">
      @if (toasts.current(); as t) {
        <div class="toast toast--{{ t.kind }}">
          <span>{{ t.text }}</span>
          <button type="button" class="toast__close" (click)="toasts.dismiss()" aria-label="Закрыть уведомление">×</button>
        </div>
      }
    </div>
  `,
})
export class Toasts {
  protected readonly toasts = inject(ToastService);
}
