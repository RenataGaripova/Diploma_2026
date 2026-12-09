import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { qty } from '../../core/labels';
import { AdminDashboard } from '../../core/models';

/** Обзор компании для администратора: остатки и резервы по всем складам. */
@Component({
  selector: 'app-overview',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Обзор компании</h1>
          <p class="page__sub">{{ company() }}</p>
        </div>
        <div class="page__actions">
          <a class="btn btn--outline" routerLink="/warehouses">Склады и города</a>
          <a class="btn btn--primary" routerLink="/employees">Пригласить сотрудника</a>
        </div>
      </div>
      @if (error(); as e) {
        <div class="load-error" role="alert"><span>{{ e }}</span>
          <button type="button" class="btn btn--outline btn--sm" (click)="load()">Повторить</button></div>
      } @else if (data(); as d) {
        @if (!d.warehouses.length) {
          <p class="note note--warn">Сначала добавьте склад (город), затем пригласите ответственных и продавцов.</p>
        }
        <section class="stats" aria-label="Сводка">
          <div class="stat"><span class="stat__label">Физический остаток</span><span class="stat__value">{{ q(d.stock.quantity) }}</span><span class="stat__hint">ед. на всех складах</span></div>
          <div class="stat"><span class="stat__label">В резерве</span><span class="stat__value">{{ q(d.stock.reserved) }}</span><span class="stat__hint">ед.</span></div>
          <div class="stat"><span class="stat__label">Доступно</span><span class="stat__value">{{ q(d.stock.available) }}</span><span class="stat__hint">ед.</span></div>
          <a class="stat stat--link" routerLink="/reservations" [class.stat--attention]="d.pending_reservations > 0">
            <span class="stat__label">Запросы на резерв</span><span class="stat__value">{{ d.pending_reservations }}</span><span class="stat__hint">ждут решения</span></a>
          @if (!single()) {
            <a class="stat stat--link" routerLink="/transfers"><span class="stat__label">В пути</span><span class="stat__value">{{ d.in_transit }}</span><span class="stat__hint">перемещений</span></a>
          }
          <a class="stat stat--link" routerLink="/purchase-requests"><span class="stat__label">Закупы</span><span class="stat__value">{{ d.open_purchases }}</span><span class="stat__hint">открытые</span></a>
        </section>
        <section class="panel">
          <header class="panel__head"><h2 class="panel__title">По складам</h2>
            <a class="panel__link" routerLink="/stock">Все остатки</a></header>
          <div class="table-wrap">
            <table class="table table--stack">
              <thead><tr><th>Склад</th><th class="num">Позиций</th><th class="num">На складе</th>
                <th class="num">В резерве</th><th class="num">Доступно</th><th class="num">Мало</th></tr></thead>
              <tbody>
                @for (w of d.warehouses; track w.id) {
                  <tr><td class="wide"><strong>{{ w.city }} · {{ w.name }}</strong></td>
                    <td class="num" data-label="Позиций">{{ w.positions }}</td>
                    <td class="num" data-label="На складе">{{ q(w.quantity) }}</td>
                    <td class="num" data-label="В резерве">{{ q(w.reserved) }}</td>
                    <td class="num" data-label="Доступно">{{ q(w.available) }}</td>
                    <td class="num" data-label="Мало" [class.neg]="w.low > 0">{{ w.low }}</td></tr>
                } @empty {
                  <tr><td colspan="6" class="table__empty">Складов пока нет</td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>
        <p class="muted">Активных сотрудников: {{ d.employees }}. Подтверждённых резервов: {{ d.approved_reservations }}.</p>
      } @else {
        <p class="muted" role="status">Загружаем…</p>
      }
    </div>
  `,
})
export class Overview {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  protected readonly single = this.auth.singleWarehouse;
  protected readonly company = () => this.auth.currentUser()?.company_name ?? '';
  protected readonly data = signal<AdminDashboard | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly q = qty;

  constructor() {
    void this.load();
  }

  async load(): Promise<void> {
    this.error.set(null);
    try {
      this.data.set(await this.api.get<AdminDashboard>('/dashboard/'));
    } catch (e) {
      this.error.set(e instanceof ApiError ? e.message : 'Не удалось загрузить обзор');
    }
  }
}
