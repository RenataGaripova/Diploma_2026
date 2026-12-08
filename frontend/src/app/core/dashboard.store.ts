import { Injectable, computed, inject, signal } from '@angular/core';
import { WarehouseApi } from './warehouse-api';
import { DashboardData, DomainError, ReservationRequest, Transfer } from './models';
import { AuthService } from './auth.service';

export interface ReservationView extends ReservationRequest {
  available: number;
  enough: boolean;
  shortage: number;
}

export interface TransferView extends Transfer {
  /** что может сделать текущий склад: отправить, принять или ничего */
  action: 'ship' | 'receive' | null;
  /** сколько сегментов прогресса закрашено (1..3) */
  step: 1 | 2 | 3;
}

export interface Toast {
  kind: 'success' | 'error';
  text: string;
}

/**
 * Состояние главной страницы склада на сигналах.
 * Компонент только рисует; все изменения проходят через API,
 * а UI берёт данные из ответа сервера, а не считает их сам.
 */
@Injectable()
export class DashboardStore {
  private readonly api = inject(WarehouseApi);
  private readonly auth = inject(AuthService);

  private readonly data = signal<DashboardData | null>(null);
  readonly loading = signal(true);
  readonly loadError = signal<string | null>(null);
  /** id строк, по которым идёт запрос: блокируем повторные клики */
  readonly busy = signal<ReadonlySet<string>>(new Set());
  readonly toast = signal<Toast | null>(null);
  private toastTimer: ReturnType<typeof setTimeout> | undefined;

  private readonly myWarehouseId = computed(() => this.auth.currentUser()?.warehouse?.id ?? null);

  readonly summary = computed(() => {
    const d = this.data();
    if (!d) return null;
    const s = d.summary;
    return {
      ...s,
      available: s.quantity - s.reservedQuantity,
      pendingReservations: d.pendingReservations.length,
    };
  });

  readonly reservations = computed<ReservationView[]>(() => {
    const d = this.data();
    if (!d) return [];
    return d.pendingReservations.map((r) => {
      const line = d.stock.find((s) => s.productId === r.product.id);
      const available = line ? line.quantity - line.reservedQuantity : 0;
      return { ...r, available, enough: available >= r.quantity, shortage: Math.max(0, r.quantity - available) };
    });
  });

  readonly transfers = computed<TransferView[]>(() => {
    const d = this.data();
    const mine = this.myWarehouseId();
    if (!d) return [];
    return d.transfers.map((t) => {
      let action: TransferView['action'] = null;
      if (t.deliveryStatus === 'pending' && t.from.id === mine) action = 'ship';
      if (t.deliveryStatus === 'in_transit' && t.to.id === mine) action = 'receive';
      const step = t.deliveryStatus === 'pending' ? 1 : t.deliveryStatus === 'in_transit' ? 2 : 3;
      return { ...t, action, step };
    });
  });

  /** Бейдж «Перемещения»: сколько ждут действия этого склада */
  readonly transfersNeedingAction = computed(() => this.transfers().filter((t) => t.action).length);
  readonly movements = computed(() => this.data()?.movements.slice(0, 4) ?? []);
  readonly unreadNotifications = computed(() => this.data()?.unreadNotifications ?? 0);

  async load(): Promise<void> {
    this.loading.set(true);
    this.loadError.set(null);
    try {
      this.data.set(await this.api.getDashboard());
    } catch {
      this.loadError.set('Не удалось загрузить данные склада. Проверьте соединение и попробуйте ещё раз');
    } finally {
      this.loading.set(false);
    }
  }

  isBusy(key: string): boolean {
    return this.busy().has(key);
  }

  approve(r: ReservationView) {
    return this.run(`r${r.id}`, () => this.api.approveReservation(r.id), `Резерв подтверждён: ${r.product.name}, ${r.quantity} ${r.product.unit}`);
  }

  reject(r: ReservationView) {
    return this.run(`r${r.id}`, () => this.api.rejectReservation(r.id), `Запрос отклонён: ${r.product.name}`);
  }

  ship(t: TransferView) {
    return this.run(`t${t.reservationId}`, () => this.api.markTransferShipped(t.reservationId), `Отмечено как отправленное: ${t.product.name}`);
  }

  receive(t: TransferView) {
    return this.run(`t${t.reservationId}`, () => this.api.confirmTransferReceived(t.reservationId), `Получение подтверждено: ${t.product.name}`);
  }

  dismissToast() {
    clearTimeout(this.toastTimer);
    this.toast.set(null);
  }

  private async run(key: string, action: () => Promise<unknown>, successText: string) {
    if (this.isBusy(key)) return;
    this.busy.update((s) => new Set(s).add(key));
    try {
      await action();
      // Берём свежие цифры с сервера: остатки могли поменять другие сотрудники
      this.data.set(await this.api.getDashboard());
      this.showToast({ kind: 'success', text: successText });
    } catch (e) {
      const text = e instanceof DomainError ? e.message : 'Действие не выполнено. Попробуйте ещё раз';
      this.showToast({ kind: 'error', text });
      // Если запрос уже обработан кем-то другим, обновляем список
      if (e instanceof DomainError) this.data.set(await this.api.getDashboard().catch(() => this.data()!));
    } finally {
      this.busy.update((s) => {
        const next = new Set(s);
        next.delete(key);
        return next;
      });
    }
  }

  private showToast(t: Toast) {
    clearTimeout(this.toastTimer);
    this.toast.set(t);
    this.toastTimer = setTimeout(() => this.toast.set(null), t.kind === 'error' ? 6000 : 3500);
  }
}
