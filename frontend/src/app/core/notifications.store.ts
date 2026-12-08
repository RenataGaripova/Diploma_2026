import { Injectable, inject, signal } from '@angular/core';
import { Api } from './api';
import { Notification, Page } from './models';

/** Колокольчик: число непрочитанных (опрос раз в минуту) и последние уведомления. */
@Injectable({ providedIn: 'root' })
export class NotificationsStore {
  private readonly api = inject(Api);
  private timer: ReturnType<typeof setInterval> | undefined;

  readonly unread = signal(0);
  readonly items = signal<Notification[]>([]);
  readonly loading = signal(false);

  start(): void {
    this.stop();
    void this.refreshCount();
    this.timer = setInterval(() => void this.refreshCount(), 60_000);
  }

  stop(): void {
    clearInterval(this.timer);
  }

  async refreshCount(): Promise<void> {
    try {
      const res = await this.api.get<{ count: number }>('/notifications/unread-count/');
      this.unread.set(res.count);
    } catch {
      /* колокольчик не главное: молча попробуем через минуту */
    }
  }

  async load(): Promise<void> {
    this.loading.set(true);
    try {
      const page = await this.api.get<Page<Notification>>('/notifications/', { page_size: 20 });
      this.items.set(page.results);
    } finally {
      this.loading.set(false);
    }
  }

  async markRead(n: Notification): Promise<void> {
    if (n.is_read) return;
    await this.api.post(`/notifications/${n.id}/read/`);
    this.items.update((list) => list.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)));
    this.unread.update((c) => Math.max(0, c - 1));
  }

  async markAllRead(): Promise<void> {
    await this.api.post('/notifications/read-all/');
    this.items.update((list) => list.map((x) => ({ ...x, is_read: true })));
    this.unread.set(0);
  }
}
