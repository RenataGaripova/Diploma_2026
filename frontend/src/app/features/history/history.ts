import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Api, ApiError } from '../../core/api';
import { HistoryRecord, Page } from '../../core/models';
import { Pager } from '../../shared/pager';

const EVENTS: Record<string, string> = {
  company_created: 'Компания создана', company_activated: 'Компания подключена',
  company_deactivated: 'Компания отключена', warehouse_created: 'Склад добавлен',
  warehouse_updated: 'Склад изменён', user_created: 'Сотрудник зарегистрирован',
  user_updated: 'Данные сотрудника изменены', user_role_changed: 'Роль изменена',
  user_warehouse_changed: 'Склад сотрудника изменён', user_deactivated: 'Сотрудник отключён',
  user_activated: 'Сотрудник включён', user_password_changed: 'Задан временный пароль',
  product_created: 'Товар добавлен', product_updated: 'Товар изменён',
  stock_received: 'Приход', stock_adjusted: 'Корректировка остатка',
  stock_written_off: 'Списание брака', stock_min_changed: 'Изменён порог «мало»',
  reservation_created: 'Запрос на резерв', reservation_approved: 'Резерв подтверждён',
  reservation_rejected: 'Резерв отклонён', reservation_shipped: 'Товар отправлен',
  reservation_delivered: 'Товар получен', reservation_reminder_sent: 'Напоминание отправлено',
  reservation_still_needed: 'Продавец: товар ещё нужен', reservation_cancelled: 'Резерв снят',
  reservation_written_off: 'Резерв списан', purchase_created: 'Запрос на закуп',
  purchase_approved: 'Закуп одобрен', purchase_rejected: 'Закуп отклонён',
  purchase_ordered: 'Закуп заказан', purchase_received: 'Закуп получен',
  purchase_cancelled: 'Закуп отменён',
};

/** История действий сотрудников компании (администратор). */
@Component({
  selector: 'app-history',
  imports: [DatePipe, Pager],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head"><div>
        <h1 class="page__title">История действий</h1>
        <p class="page__sub">Кто, когда и что сделал в компании</p>
      </div></div>
      <section class="panel" [attr.aria-busy]="loading()">
        @if (error(); as e) { <div class="load-error" role="alert"><span>{{ e }}</span></div> }
        <div class="table-wrap">
          <table class="table table--stack">
            <thead><tr><th>Когда</th><th>Действие</th><th>Объект</th><th>Кто</th><th>Комментарий</th></tr></thead>
            <tbody>
              @for (h of items(); track h.id) {
                <tr>
                  <td data-label="Когда">{{ h.created_at | date: 'dd.MM.yy, HH:mm' }}</td>
                  <td data-label="Действие">{{ events[h.event] ?? h.event_display }}</td>
                  <td class="wide" data-label="Объект">{{ h.target?.name ?? '—' }}</td>
                  <td data-label="Кто">{{ h.user?.full_name ?? 'Система' }}</td>
                  <td data-label="Комментарий">{{ h.comment || '—' }}</td>
                </tr>
              } @empty {
                <tr><td colspan="5" class="table__empty">{{ loading() ? 'Загружаем…' : 'Записей нет' }}</td></tr>
              }
            </tbody>
          </table>
        </div>
        <app-pager [page]="page()" [count]="count()" (go)="reload($event)" />
      </section>
    </div>
  `,
})
export class HistoryPage {
  private readonly api = inject(Api);
  protected readonly items = signal<HistoryRecord[]>([]);
  protected readonly count = signal(0);
  protected readonly page = signal(1);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly events = EVENTS;

  constructor() {
    void this.reload(1);
  }

  async reload(page: number): Promise<void> {
    this.loading.set(true);
    try {
      const res = await this.api.get<Page<HistoryRecord>>('/history/', { page });
      this.items.set(res.results);
      this.count.set(res.count);
      this.page.set(page);
    } catch (e) {
      this.error.set(e instanceof ApiError ? e.message : 'Не удалось загрузить историю');
    } finally {
      this.loading.set(false);
    }
  }
}
