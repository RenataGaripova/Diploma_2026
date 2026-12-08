import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { MOVEMENT_TYPE, qty, unit } from '../../core/labels';
import { Movement, MovementType, Page, WarehouseBrief } from '../../core/models';
import { Pager } from '../../shared/pager';

/** Журнал движений: кто, когда, что и на сколько изменил. */
@Component({
  selector: 'app-movements',
  imports: [DatePipe, Pager],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Журнал движений</h1>
          <p class="page__sub">Остаток меняется только через этот журнал и операции с резервом</p>
        </div>
      </div>
      <form class="filters" (submit)="$event.preventDefault(); reload(1)">
        <label class="label">Товар
          <input class="input" type="search" placeholder="Название или артикул" [value]="search()"
                 (input)="search.set($any($event.target).value)" />
        </label>
        <label class="label">Операция
          <select class="select" (change)="type.set($any($event.target).value); reload(1)">
            <option value="">Все</option>
            @for (t of types; track t) { <option [value]="t">{{ labels[t].label }}</option> }
          </select>
        </label>
        @if (isAdmin && !single()) {
          <label class="label">Склад
            <select class="select" (change)="warehouse.set($any($event.target).value); reload(1)">
              <option value="">Все склады</option>
              @for (w of warehouses(); track w.id) { <option [value]="w.id">{{ w.city }} · {{ w.name }}</option> }
            </select>
          </label>
        }
        <label class="label">С
          <input class="input" type="date" [value]="from()" (change)="from.set($any($event.target).value)" />
        </label>
        <label class="label">По
          <input class="input" type="date" [value]="to()" (change)="to.set($any($event.target).value)" />
        </label>
        <button type="submit" class="btn btn--outline">Показать</button>
      </form>
      <section class="panel" [attr.aria-busy]="loading()">
        @if (error(); as e) {
          <div class="load-error" role="alert"><span>{{ e }}</span></div>
        } @else {
          <div class="table-wrap">
            <table class="table table--stack">
              <thead>
                <tr><th>Дата и время</th><th>Товар</th>@if (!single()) {<th>Склад</th>}<th>Операция</th>
                  <th class="num">Изменение</th><th>Комментарий</th><th>Пользователь</th></tr>
              </thead>
              <tbody>
                @for (m of items(); track m.id) {
                  <tr>
                    <td data-label="Дата">{{ m.created_at | date: 'dd.MM.yy, HH:mm' }}</td>
                    <td class="wide">{{ m.product.name }} <span class="muted">{{ m.product.sku }}</span></td>
                    @if (!single()) { <td data-label="Склад">{{ m.warehouse.city }}</td> }
                    <td data-label="Операция"><span class="chip chip--{{ labels[m.type].tone }}">{{ labels[m.type].label }}</span></td>
                    <td class="num" data-label="Изменение" [class.pos]="+m.quantity > 0" [class.neg]="+m.quantity < 0">
                      {{ +m.quantity > 0 ? '+' : '−' }}{{ q(abs(m.quantity)) }} {{ u(m.product.unit) }}
                    </td>
                    <td data-label="Комментарий">{{ m.comment || (m.reservation ? 'Резерв #' + m.reservation : '—') }}</td>
                    <td data-label="Кто">{{ m.created_by.full_name }}</td>
                  </tr>
                } @empty {
                  <tr><td colspan="7" class="table__empty">{{ loading() ? 'Загружаем журнал…' : 'Движений нет' }}</td></tr>
                }
              </tbody>
            </table>
          </div>
          <app-pager [page]="page()" [count]="count()" (go)="reload($event)" />
        }
      </section>
    </div>
  `,
})
export class Movements {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  protected readonly isAdmin = this.auth.role() === 'admin';
  protected readonly single = this.auth.singleWarehouse;
  protected readonly items = signal<Movement[]>([]);
  protected readonly count = signal(0);
  protected readonly page = signal(1);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly search = signal('');
  protected readonly type = signal('');
  protected readonly warehouse = signal('');
  protected readonly from = signal('');
  protected readonly to = signal('');
  protected readonly warehouses = signal<WarehouseBrief[]>([]);
  protected readonly labels = MOVEMENT_TYPE;
  protected readonly types = Object.keys(MOVEMENT_TYPE) as MovementType[];
  protected readonly q = qty;
  protected readonly u = unit;
  protected readonly abs = (v: string) => Math.abs(Number(v));

  constructor() {
    void this.reload(1);
    if (this.isAdmin) void this.api.get<WarehouseBrief[]>('/warehouses/').then((w) => this.warehouses.set(w)).catch(() => {});
  }

  async reload(page = this.page()): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      const res = await this.api.get<Page<Movement>>('/movements/', {
        page,
        search: this.search().trim(),
        type: this.type(),
        warehouse: this.warehouse(),
        date_from: this.from(),
        date_to: this.to(),
      });
      this.items.set(res.results);
      this.count.set(res.count);
      this.page.set(page);
    } catch (e) {
      this.error.set(e instanceof ApiError ? e.message : 'Не удалось загрузить журнал');
    } finally {
      this.loading.set(false);
    }
  }
}
