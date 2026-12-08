import { Injectable, signal } from '@angular/core';

export interface Toast {
  kind: 'success' | 'error';
  text: string;
}

/** Короткие сообщения внизу экрана: «Резерв подтверждён», ошибки. */
@Injectable({ providedIn: 'root' })
export class ToastService {
  readonly current = signal<Toast | null>(null);
  private timer: ReturnType<typeof setTimeout> | undefined;

  success(text: string): void {
    this.show({ kind: 'success', text });
  }

  error(text: string): void {
    this.show({ kind: 'error', text });
  }

  dismiss(): void {
    clearTimeout(this.timer);
    this.current.set(null);
  }

  private show(toast: Toast): void {
    clearTimeout(this.timer);
    this.current.set(toast);
    this.timer = setTimeout(() => this.current.set(null), toast.kind === 'error' ? 6000 : 3500);
  }
}
