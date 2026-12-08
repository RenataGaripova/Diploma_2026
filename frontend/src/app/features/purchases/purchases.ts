import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { PURCHASE_ACTION, PURCHASE_STATUS, qty, unit } from '../../core/labels';
import { Page, Product, Purchase, PurchaseStatus } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { Dialog } from '../../shared/dialog';
import { Pager } from '../../shared/pager';
import { ProductPicker } from '../../shared/product-picker';

/** Запросы на закуп: продавец создаёт, админ и ответственный меняют статус. */
@Component({
  selector: 'app-purchases',
  imports: [DatePipe, Pager, Dialog, ProductPicker],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './purchases.html',
})
export class PurchasesPage {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);

  readonly id = input<string>();

  protected readonly isSeller = computed(() => this.auth.role() === 'seller');
  protected readonly single = this.auth.singleWarehouse;
  protected readonly items = signal<Purchase[]>([]);
  protected readonly count = signal(0);
  protected readonly page = signal(1);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly status = signal('');
  protected readonly highlight = signal<number | null>(null);
  protected readonly busy = signal<number | null>(null);
  protected readonly statuses = PURCHASE_STATUS;
  protected readonly statusList = Object.keys(PURCHASE_STATUS) as PurchaseStatus[];
  protected readonly actionLabel = PURCHASE_ACTION;
  protected readonly q = qty;
  protected readonly u = unit;

  // создание (продавец)
  protected readonly creating = signal(false);
  protected readonly byName = signal(false);
  protected readonly product = signal<Product | null>(null);
  protected readonly productName = signal('');
  protected readonly amount = signal('');
  protected readonly comment = signal('');
  protected readonly errors = signal<Record<string, string>>({});
  protected readonly saving = signal(false);

  // смена статуса с комментарием (отклонение)
  protected readonly changing = signal<{ p: Purchase; status: PurchaseStatus } | null>(null);
  protected readonly changeComment = signal('');

  constructor() {
    void this.reload(1);
    effect(() => {
      const id = this.id();
      untracked(() => this.highlight.set(id && /^\d+$/.test(id) ? Number(id) : null));
    });
  }

  async reload(page = this.page()): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      const res = await this.api.get<Page<Purchase>>('/purchase-requests/', {
        page,
        status: this.status() ? [this.status()] : null,
      });
      this.items.set(res.results);
      this.count.set(res.count);
      this.page.set(page);
    } catch (e) {
      this.error.set(e instanceof ApiError ? e.message : 'Не удалось загрузить запросы');
    } finally {
      this.loading.set(false);
    }
  }

  protected openCreate(): void {
    this.byName.set(false);
    this.product.set(null);
    this.productName.set('');
    this.amount.set('');
    this.comment.set('');
    this.errors.set({});
    this.creating.set(true);
  }

  protected async create(event: Event): Promise<void> {
    event.preventDefault();
    const n = Number(this.amount().replace(',', '.'));
    const errors: Record<string, string> = {};
    if (this.byName() ? !this.productName().trim() : !this.product()) {
      errors['product'] = this.byName() ? 'Введите название товара' : 'Выберите товар или введите название вручную';
    }
    if (!(n > 0)) errors['quantity'] = 'Укажите количество больше нуля';
    this.errors.set(errors);
    if (Object.keys(errors).length) return;
    this.saving.set(true);
    try {
      await this.api.post<Purchase>('/purchase-requests/', {
        product: this.byName() ? null : this.product()!.id,
        product_name: this.byName() ? this.productName().trim() : '',
        quantity: String(n),
        comment: this.comment().trim(),
      });
      this.creating.set(false);
      this.toast.success('Запрос на закуп отправлен администратору и складу');
      void this.reload(1);
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      this.errors.set(err?.fields ?? {});
      if (!err || !Object.keys(err.fields).length) this.toast.error(err?.message ?? 'Запрос не отправлен');
    } finally {
      this.saving.set(false);
    }
  }

  protected ask(p: Purchase, status: PurchaseStatus): void {
    if (status === 'rejected' || status === 'cancelled') {
      this.changeComment.set('');
      this.changing.set({ p, status });
    } else {
      void this.setStatus(p, status, '');
    }
  }

  protected async confirmChange(event: Event): Promise<void> {
    event.preventDefault();
    const c = this.changing();
    if (!c) return;
    await this.setStatus(c.p, c.status, this.changeComment().trim());
    this.changing.set(null);
  }

  private async setStatus(p: Purchase, status: PurchaseStatus, comment: string): Promise<void> {
    this.busy.set(p.id);
    try {
      const fresh = await this.api.post<Purchase>(`/purchase-requests/${p.id}/status/`, { status, comment });
      this.items.update((list) => list.map((x) => (x.id === fresh.id ? fresh : x)));
      this.toast.success(
        status === 'received'
          ? 'Отмечено «Получен». Не забудьте оформить приход — остаток сам не меняется'
          : `Статус: ${PURCHASE_STATUS[status].label}`,
      );
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Статус не изменён');
      void this.reload();
    } finally {
      this.busy.set(null);
    }
  }
}
