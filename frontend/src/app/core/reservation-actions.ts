import { Injectable, inject } from '@angular/core';
import { Api, ApiError } from './api';
import { qty, unit } from './labels';
import { Reservation, ReservationAction } from './models';
import { ToastService } from './toast.service';

const PATHS: Record<Exclude<ReservationAction, 'answer'>, string> = {
  approve: 'approve',
  reject: 'reject',
  ship: 'ship',
  receive: 'receive',
  release: 'release',
  write_off: 'write-off',
};

export const ACTION_LABELS: Record<ReservationAction, string> = {
  approve: 'Подтвердить',
  reject: 'Отклонить',
  ship: 'Отметить как отправленный',
  receive: 'Подтвердить получение',
  release: 'Снять резерв',
  write_off: 'Списать резерв',
  answer: 'Ответить',
};

/** Действия с резервом: запрос к серверу и сообщение о результате. */
@Injectable({ providedIn: 'root' })
export class ReservationActions {
  private readonly api = inject(Api);
  private readonly toast = inject(ToastService);

  /** Возвращает обновлённый резерв или null при ошибке (сообщение уже показано). */
  async run(r: Reservation, action: Exclude<ReservationAction, 'answer'>, comment = ''): Promise<Reservation | null> {
    try {
      const fresh = await this.api.post<Reservation>(`/reservations/${r.id}/${PATHS[action]}/`, { comment });
      this.toast.success(this.successText(fresh, action));
      return fresh;
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Действие не выполнено. Попробуйте ещё раз');
      return null;
    }
  }

  async answer(r: Reservation, stillNeeded: boolean): Promise<Reservation | null> {
    try {
      const fresh = await this.api.post<Reservation>(`/reservations/${r.id}/answer/`, { still_needed: stillNeeded });
      this.toast.success(stillNeeded ? 'Резерв продлён ещё на 7 дней' : 'Резерв снят, товар снова доступен');
      return fresh;
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось отправить ответ');
      return null;
    }
  }

  private successText(r: Reservation, action: Exclude<ReservationAction, 'answer'>): string {
    const what = `${r.product.name}, ${qty(r.quantity)} ${unit(r.product.unit)}`;
    switch (action) {
      case 'approve':
        return `Резерв подтверждён: ${what}`;
      case 'reject':
        return `Запрос отклонён: ${r.product.name}`;
      case 'ship':
        return `Отмечено как отправленное: ${what}`;
      case 'receive':
        return `Получение подтверждено: ${what}`;
      case 'release':
        return `Резерв снят: ${what}`;
      case 'write_off':
        return `Резерв списан: ${what}`;
    }
  }
}
