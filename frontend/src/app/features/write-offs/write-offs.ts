import { ChangeDetectionStrategy, Component, computed, inject, signal, viewChildren } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { qty, unit } from '../../core/labels';
import { Product, StockRow } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { ProductPicker } from '../../shared/product-picker';

type Mode = 'adjust' | 'write-off';

/**
 * Ручная корректировка после пересчёта и списание брака на своём складе.
 * Остаток не может стать меньше зарезервированного; списать можно только доступное.
 */
@Component({
  selector: 'app-write-offs',
  imports: [ProductPicker, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Списание и корректировка</h1>
          <p class="page__sub">Склад «{{ warehouse()?.name }}». Каждое изменение попадает в журнал движений.</p>
        </div>
        <div class="page__actions"><a class="btn btn--outline" routerLink="/movements">Журнал движений</a></div>
      </div>

      <nav class="tabs" aria-label="Операция">
        <button type="button" [attr.aria-selected]="mode() === 'adjust'" (click)="setMode('adjust')">Корректировка после пересчёта</button>
        <button type="button" [attr.aria-selected]="mode() === 'write-off'" (click)="setMode('write-off')">Списание брака</button>
      </nav>

      <section class="panel">
        <form class="form wo" (submit)="submit($event)" novalidate>
          <label class="label" for="wo-product">Товар</label>
          <app-product-picker inputId="wo-product" [invalid]="!!errors()['product']" (picked)="pick($event)" />
          @if (errors()['product']; as m) { <p class="field-error">{{ m }}</p> }
          @if (stock(); as s) {
            <p class="muted">На складе {{ q(s.quantity) }}, в резерве {{ q(s.reserved_quantity) }}, доступно {{ q(s.available_quantity) }} {{ u(s.product.unit) }}</p>
          } @else if (product()) {
            <p class="muted">Этого товара нет на вашем складе</p>
          }
          <div class="form-row">
            <label class="label">{{ mode() === 'adjust' ? 'Фактическое количество после пересчёта' : 'Сколько списать' }}
              <input class="input" inputmode="decimal" autocomplete="off" [value]="amount()"
                     (input)="amount.set($any($event.target).value)" [attr.aria-invalid]="!!errors()['quantity'] || null" />
              @if (errors()['quantity']; as m) { <span class="field-error">{{ m }}</span> }
            </label>
            <label class="label">{{ mode() === 'adjust' ? 'Причина' : 'Причина (брак, порча…)' }}
              <input class="input" maxlength="500" [value]="comment()" (input)="comment.set($any($event.target).value)"
                     [attr.aria-invalid]="!!errors()['comment'] || null" />
              @if (errors()['comment']; as m) { <span class="field-error">{{ m }}</span> }
            </label>
          </div>
          @if (mode() === 'adjust' && delta() !== null) {
            <p class="note">Изменение: {{ delta()! > 0 ? '+' : '' }}{{ q(delta()!) }}</p>
          }
          @if (formError(); as e) { <p class="field-error" role="alert">{{ e }}</p> }
          <div class="form-actions">
            <button type="submit" class="btn btn--primary" [disabled]="saving() || !stock()" [attr.aria-busy]="saving()">
              {{ mode() === 'adjust' ? 'Сохранить корректировку' : 'Списать' }}
            </button>
          </div>
        </form>
      </section>
    </div>
  `,
  styles: `.wo { padding: 14px; max-width: 640px; }`,
})
export class WriteOffs {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly pickers = viewChildren(ProductPicker);

  protected readonly warehouse = computed(() => this.auth.currentUser()?.warehouse_detail ?? null);
  protected readonly mode = signal<Mode>('adjust');
  protected readonly product = signal<Product | null>(null);
  protected readonly stock = signal<StockRow | null>(null);
  protected readonly amount = signal('');
  protected readonly comment = signal('');
  protected readonly errors = signal<Record<string, string>>({});
  protected readonly formError = signal<string | null>(null);
  protected readonly saving = signal(false);
  protected readonly q = qty;
  protected readonly u = unit;

  protected readonly delta = computed(() => {
    const s = this.stock();
    const n = Number(this.amount().replace(',', '.'));
    if (!s || this.amount().trim() === '' || !Number.isFinite(n)) return null;
    return n - Number(s.quantity);
  });

  protected setMode(mode: Mode): void {
    this.mode.set(mode);
    this.errors.set({});
    this.formError.set(null);
  }

  protected async pick(product: Product | null): Promise<void> {
    this.product.set(product);
    this.stock.set(null);
    if (!product) return;
    const res = await this.api.get<{ results: StockRow[] }>('/stock/', {
      warehouse: this.warehouse()?.id,
      search: product.sku,
    });
    this.stock.set(res.results.find((r) => r.product.id === product.id) ?? null);
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    this.formError.set(null);
    const product = this.product();
    const n = Number(this.amount().replace(',', '.'));
    const errors: Record<string, string> = {};
    if (!product) errors['product'] = 'Выберите товар';
    if (this.amount().trim() === '' || !Number.isFinite(n) || n < 0 || (this.mode() === 'write-off' && n <= 0)) {
      errors['quantity'] = 'Укажите количество';
    }
    if (!this.comment().trim()) errors['comment'] = 'Укажите причину';
    this.errors.set(errors);
    if (!product || Object.keys(errors).length) return;

    this.saving.set(true);
    try {
      const row = await this.api.post<StockRow>(`/stock/${this.mode()}/`, {
        product: product.id,
        quantity: String(n),
        comment: this.comment().trim(),
      });
      this.stock.set(row);
      this.toast.success(
        this.mode() === 'adjust'
          ? `Остаток исправлен: ${product.name} — ${qty(row.quantity)} ${unit(product.unit)}`
          : `Списано: ${product.name}, ${qty(n)} ${unit(product.unit)}`,
      );
      this.amount.set('');
      this.comment.set('');
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      this.errors.set(err?.fields ?? {});
      this.formError.set(err && !Object.keys(err.fields).length ? err.message : null);
    } finally {
      this.saving.set(false);
    }
  }
}
