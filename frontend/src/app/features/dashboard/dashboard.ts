import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { DELIVERY_STATUS, MOVEMENT_TYPE, qty, unit } from '../../core/labels';
import { ManagerDashboard, Movement, Page, Reservation } from '../../core/models';
import { ReservationCard } from '../reservations/reservation-card';

/**
 * Главная склада (ответственный). Все цифры с сервера: после любого
 * действия данные загружаются заново, а не досчитываются в браузере.
 */
@Component({
  selector: 'app-dashboard',
  imports: [DatePipe, RouterLink, ReservationCard],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Dashboard {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  protected readonly warehouse = computed(() => this.auth.currentUser()?.warehouse_detail ?? null);
  protected readonly single = this.auth.singleWarehouse;
  protected readonly today = new Date();

  protected readonly summary = signal<ManagerDashboard | null>(null);
  protected readonly reservations = signal<Reservation[]>([]);
  protected readonly reviewCount = signal(0);
  protected readonly transfers = signal<Reservation[]>([]);
  protected readonly movements = signal<Movement[]>([]);
  protected readonly loading = signal(true);
  protected readonly loadError = signal<string | null>(null);

  protected readonly movementLabels = MOVEMENT_TYPE;
  protected readonly deliveryLabels = DELIVERY_STATUS;
  protected readonly q = qty;
  protected readonly u = unit;
  protected readonly abs = (v: string) => Math.abs(Number(v));

  constructor() {
    void this.load();
  }

  async load(): Promise<void> {
    this.loadError.set(null);
    try {
      const [summary, review, transfers, movements] = await Promise.all([
        this.api.get<ManagerDashboard>('/dashboard/'),
        this.api.get<Page<Reservation>>('/reservations/', { box: 'review', page_size: 3 }),
        this.single()
          ? Promise.resolve({ results: [], count: 0 } as unknown as Page<Reservation>)
          : this.api.get<Page<Reservation>>('/reservations/', { box: 'transfers', status: ['approved'], page_size: 3 }),
        this.api.get<Page<Movement>>('/movements/', { page_size: 5 }),
      ]);
      this.summary.set(summary);
      this.reservations.set(review.results);
      this.reviewCount.set(review.count);
      this.transfers.set(transfers.results);
      this.movements.set(movements.results);
    } catch (e) {
      this.loadError.set(
        e instanceof ApiError && e.status === 0
          ? e.message
          : 'Не удалось загрузить данные склада. Проверьте соединение и попробуйте ещё раз',
      );
    } finally {
      this.loading.set(false);
    }
  }
}
