import { ChangeDetectionStrategy, Component, computed, inject, input, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { qty, unit } from '../../core/labels';
import { Page, Product, Reservation, StockRow, WarehouseBrief } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { Dialog } from '../../shared/dialog';
import { Pager } from '../../shared/pager';

/**
 * Остатки. Продавец видит все склады компании и резервирует товар;
 * ответственный — свой склад и порог «мало»; админ — все склады.
 */
@Component({
  selector: 'app-stock',
  imports: [Pager, Dialog, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './stock.html',
  styles: `
    .low { color: var(--c-danger-text); font-weight: 600; }
    .min-input { width: 90px; min-height: 30px; padding: 4px 8px; }
    .table td.wrap { white-space: normal; }
    .table { min-width: 560px; }
  `,
})
export class StockPage {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly router = inject(Router);

  /** ?q= из поиска в шапке */
  readonly q = input<string>();

  protected readonly role = this.auth.role;
  protected readonly single = this.auth.singleWarehouse;
  protected readonly myWarehouse = computed(() => this.auth.currentUser()?.warehouse_detail ?? null);
  protected readonly isManager = computed(() => this.role() === 'warehouse_manager');
  protected readonly isSeller = computed(() => this.role() === 'seller');
  protected readonly isAdmin = computed(() => this.role() === 'admin');
  protected readonly downloading = signal(false);

  protected readonly rows = signal<StockRow[]>([]);
  protected readonly count = signal(0);
  protected readonly page = signal(1);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly search = signal('');
  protected readonly warehouse = signal('');
  protected readonly lowOnly = signal(false);
  protected readonly warehouses = signal<WarehouseBrief[]>([]);

  // резерв (продавец)
  protected readonly reserving = signal<StockRow | null>(null);
  protected readonly reserveQty = signal('');
  protected readonly reserveComment = signal('');
  protected readonly reserveError = signal<string | null>(null);
  protected readonly saving = signal(false);

  protected readonly q3 = qty;
  protected readonly u = unit;

  constructor() {
    queueMicrotask(() => {
      this.search.set(this.q() ?? '');
      if (this.isManager() && this.myWarehouse()) this.warehouse.set(String(this.myWarehouse()!.id));
      void this.reload(1);
    });
    if (!this.single()) {
      void this.api.get<WarehouseBrief[]>('/warehouses/').then((w) => this.warehouses.set(w)).catch(() => {});
    }
  }

  async reload(page = this.page()): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      const res = await this.api.get<Page<StockRow>>('/stock/', {
        page,
        search: this.search().trim(),
        warehouse: this.warehouse(),
        low: this.lowOnly() || null,
        in_stock: this.isSeller() || null,
      });
      this.rows.set(res.results);
      this.count.set(res.count);
      this.page.set(page);
    } catch (e) {
      this.error.set(e instanceof ApiError ? e.message : 'Не удалось загрузить остатки');
    } finally {
      this.loading.set(false);
    }
  }

  protected isMine(row: StockRow): boolean {
    return this.isManager() && row.warehouse.id === this.myWarehouse()?.id;
  }

  /** Excel со всеми складами компании; фильтры страницы не влияют. */
  protected async downloadStock(): Promise<void> {
    this.downloading.set(true);
    try {
      await this.api.download('/stock/export/', 'ostatki.xlsx');
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось скачать остатки');
    } finally {
      this.downloading.set(false);
    }
  }

  protected async saveMin(row: StockRow, event: Event): Promise<void> {
    const raw = (event.target as HTMLInputElement).value.trim().replace(',', '.');
    const value = raw === '' ? null : raw;
    if (value !== null && !(Number(value) >= 0)) {
      this.toast.error('Минимум — число не меньше нуля');
      return;
    }
    if ((row.min_quantity === null ? null : Number(row.min_quantity)) === (value === null ? null : Number(value))) return;
    try {
      const fresh = await this.api.post<StockRow>('/stock/min-level/', { product: row.product.id, min_quantity: value });
      this.rows.update((list) =>
        list.map((r) => (r.product.id === fresh.product.id && r.warehouse.id === fresh.warehouse.id ? fresh : r)),
      );
      this.toast.success(value === null ? 'Порог убран' : `Порог «мало»: ${qty(value)} ${unit(row.product.unit)}`);
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось сохранить порог');
    }
  }

  protected openReserve(row: StockRow): void {
    this.reserveQty.set('');
    this.reserveComment.set('');
    this.reserveError.set(null);
    this.reserving.set(row);
  }

  protected async reserve(event: Event): Promise<void> {
    event.preventDefault();
    const row = this.reserving();
    if (!row) return;
    const amount = Number(this.reserveQty().replace(',', '.'));
    if (!(amount > 0)) {
      this.reserveError.set('Укажите количество больше нуля');
      return;
    }
    if (amount > Number(row.available_quantity)) {
      this.reserveError.set(`Доступно только ${qty(row.available_quantity)} ${unit(row.product.unit)}`);
      return;
    }
    this.saving.set(true);
    try {
      const r = await this.api.post<Reservation>('/reservations/', {
        product: row.product.id,
        source_warehouse: row.warehouse.id,
        quantity: String(amount),
        comment: this.reserveComment().trim(),
      });
      this.reserving.set(null);
      this.toast.success(
        r.needs_delivery
          ? `Запрос отправлен складу ${r.source_warehouse.city}. После подтверждения товар привезут в ${r.destination_warehouse.city}`
          : 'Запрос на резерв отправлен ответственному склада',
      );
      void this.router.navigate(['/reservations']);
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      this.reserveError.set(err?.fields['quantity'] ?? err?.message ?? 'Не удалось отправить запрос');
    } finally {
      this.saving.set(false);
    }
  }

  protected isOtherCity(row: StockRow): boolean {
    return row.warehouse.id !== this.myWarehouse()?.id;
  }
}
