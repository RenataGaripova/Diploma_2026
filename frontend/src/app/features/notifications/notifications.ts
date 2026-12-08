import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { Router } from '@angular/router';
import { Notification } from '../../core/models';
import { NotificationsStore } from '../../core/notifications.store';

@Component({
  selector: 'app-notifications',
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div><h1 class="page__title">Уведомления</h1></div>
        @if (store.unread() > 0) {
          <div class="page__actions">
            <button type="button" class="btn btn--outline" (click)="store.markAllRead()">Прочитать все</button>
          </div>
        }
      </div>
      <section class="panel" [attr.aria-busy]="store.loading()">
        <div class="rows">
          @for (n of store.items(); track n.id) {
            <article class="row" [style.background]="n.is_read ? null : 'var(--c-primary-soft)'">
              <div class="row__main">
                <p class="row__title">{{ n.message }}</p>
                <p class="row__meta">{{ n.created_at | date: 'd MMMM, HH:mm' }}</p>
              </div>
              <div class="row__side">
                <button type="button" class="btn btn--outline btn--sm" (click)="open(n)">Открыть</button>
              </div>
            </article>
          } @empty {
            <p class="panel__empty">{{ store.loading() ? 'Загружаем…' : 'Уведомлений нет' }}</p>
          }
        </div>
      </section>
    </div>
  `,
})
export class NotificationsPage {
  protected readonly store = inject(NotificationsStore);
  private readonly router = inject(Router);

  constructor() {
    void this.store.load();
  }

  protected open(n: Notification): void {
    void this.store.markRead(n);
    if (n.reservation) this.router.navigate(['/reservations'], { queryParams: { id: n.reservation } });
    else if (n.purchase_request) this.router.navigate(['/purchase-requests'], { queryParams: { id: n.purchase_request } });
  }
}
