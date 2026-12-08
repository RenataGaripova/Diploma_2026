import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { DashboardStore } from '../../core/dashboard.store';
import { DeliveryStatus, MovementType } from '../../core/models';

const MOVEMENT_LABELS: Record<MovementType, { label: string; tone: string }> = {
  receipt: { label: 'Приход', tone: 'green' },
  adjustment: { label: 'Ручная корректировка', tone: 'grey' },
  reservation_write_off: { label: 'Списание резерва', tone: 'grey' },
  write_off: { label: 'Списание (брак)', tone: 'red' },
  transfer_out: { label: 'Отправка', tone: 'blue' },
  transfer_in: { label: 'Получение', tone: 'blue' },
};

const DELIVERY_LABELS: Record<DeliveryStatus, { label: string; tone: string }> = {
  pending: { label: 'Ожидает отправки', tone: 'amber' },
  in_transit: { label: 'В пути', tone: 'blue' },
  delivered: { label: 'Доставлен', tone: 'green' },
};

@Component({
  selector: 'app-dashboard',
  imports: [DecimalPipe, DatePipe, RouterLink],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Dashboard {
  protected readonly store = inject(DashboardStore);
  private readonly auth = inject(AuthService);
  protected readonly warehouse = computed(() => this.auth.currentUser()?.warehouse ?? null);
  protected readonly today = new Date();

  /** На главной — первые три запроса, остальные по ссылке «Все запросы» */
  protected readonly reservations = computed(() => this.store.reservations().slice(0, 3));
  protected readonly transfers = computed(() => this.store.transfers().slice(0, 3));

  protected readonly movementLabels = MOVEMENT_LABELS;
  protected readonly deliveryLabels = DELIVERY_LABELS;
  protected readonly steps = [1, 2, 3] as const;
}
