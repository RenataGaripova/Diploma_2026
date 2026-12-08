import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject, signal, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { qty, unit } from '../../core/labels';
import { Movement, Page, Product, ProductStock } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { ProductPicker } from '../../shared/product-picker';

/** Приход товара на склад ответственного: запись в журнал увеличивает остаток. */
@Component({
  selector: 'app-receipts',
  imports: [ProductPicker, DatePipe, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Приход товара</h1>
          <p class="page__sub">На склад «{{ warehouse()?.name }}», {{ warehouse()?.city }}. Нет товара в списке — сначала добавьте его.</p>
        </div>
        <div class="page__actions">
          <a class="btn btn--outline" routerLink="/products/new">Добавить товар</a>
        </div>
      </div>

      <section class="panel">
        <header class="panel__head"><h2 class="panel__title">Оформить приход</h2></header>
        <form class="form receipt-form" (submit)="submit($event)" novalidate>
          <label class="label" for="rc-product">Товар</label>
          <app-product-picker inputId="rc-product" [invalid]="!!errors()['product']" (picked)="product.set($event)" />
          @if (errors()['product']; as m) { <p class="field-error">{{ m }}</p> }
          @if (product(); as p) {
            <p class="muted">Сейчас на складе: {{ current(p) }} {{ u(p.unit) }}</p>
          }
          <div class="form-row">
            <label class="label">Количество{{ product() ? ', ' + u(product()!.unit) : '' }}
              <input class="input" inputmode="decimal" autocomplete="off" [value]="amount()"
                     (input)="amount.set($any($event.target).value)" [attr.aria-invalid]="!!errors()['quantity'] || null" />
              @if (errors()['quantity']; as m) { <span class="field-error">{{ m }}</span> }
            </label>
            <label class="label">Комментарий <span class="hint">накладная, поставщик</span>
              <input class="input" maxlength="500" [value]="comment()" (input)="comment.set($any($event.target).value)" />
            </label>
          </div>
          <p class="note">Если товар пришёл по запросу на закуп, отметьте закуп «Получен» — это не меняет остаток, приход оформляется здесь.</p>
          <div class="form-actions">
            <button type="submit" class="btn btn--primary" [disabled]="saving()" [attr.aria-busy]="saving()">Оформить приход</button>
          </div>
        </form>
      </section>

      <section class="panel">
        <header class="panel__head">
          <h2 class="panel__title">Последние приходы</h2>
          <a class="panel__link" routerLink="/movements">Журнал движений</a>
        </header>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>Дата</th><th>Товар</th><th class="num">Количество</th><th>Комментарий</th><th>Кто</th></tr></thead>
            <tbody>
              @for (m of recent(); track m.id) {
                <tr>
                  <td>{{ m.created_at | date: 'dd.MM, HH:mm' }}</td>
                  <td>{{ m.product.name }}</td>
                  <td class="num pos">+{{ q(m.quantity) }} {{ u(m.product.unit) }}</td>
                  <td>{{ m.comment || '—' }}</td>
                  <td>{{ m.created_by.full_name }}</td>
                </tr>
              } @empty {
                <tr><td colspan="5" class="table__empty">Приходов пока нет</td></tr>
              }
            </tbody>
          </table>
        </div>
      </section>
    </div>
  `,
  styles: `.receipt-form { padding: 14px; max-width: 640px; }`,
})
export class Receipts {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly picker = viewChild(ProductPicker);

  protected readonly warehouse = computed(() => this.auth.currentUser()?.warehouse_detail ?? null);
  protected readonly product = signal<Product | null>(null);
  protected readonly amount = signal('');
  protected readonly comment = signal('');
  protected readonly errors = signal<Record<string, string>>({});
  protected readonly saving = signal(false);
  protected readonly recent = signal<Movement[]>([]);
  protected readonly q = qty;
  protected readonly u = unit;

  constructor() {
    void this.loadRecent();
  }

  protected current(p: Product): string {
    const mine = p.stocks.find((s: ProductStock) => s.warehouse.id === this.warehouse()?.id);
    return qty(mine?.quantity ?? 0);
  }

  private async loadRecent(): Promise<void> {
    try {
      const page = await this.api.get<Page<Movement>>('/movements/', { type: 'receipt', page_size: 8 });
      this.recent.set(page.results);
    } catch {
      this.recent.set([]);
    }
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    const product = this.product();
    const amount = Number(this.amount().replace(',', '.'));
    const errors: Record<string, string> = {};
    if (!product) errors['product'] = 'Выберите товар из списка';
    if (!(amount > 0)) errors['quantity'] = 'Укажите количество больше нуля';
    this.errors.set(errors);
    if (!product || Object.keys(errors).length) return;

    this.saving.set(true);
    try {
      await this.api.post(`/products/${product.id}/stock/`, {
        warehouse: this.warehouse()?.id,
        quantity: String(amount),
        comment: this.comment().trim(),
      });
      this.toast.success(`Приход оформлен: ${product.name}, +${qty(amount)} ${unit(product.unit)}`);
      this.amount.set('');
      this.comment.set('');
      this.product.set(null);
      this.picker()?.reset();
      void this.loadRecent();
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      this.errors.set(err?.fields ?? {});
      if (!err || !Object.keys(err.fields).length) this.toast.error(err?.message ?? 'Приход не оформлен');
    } finally {
      this.saving.set(false);
    }
  }
}
