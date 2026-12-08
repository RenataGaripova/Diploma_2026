import { DeliveryStatus, MovementType, PurchaseStatus, ReservationStatus, UserRole } from './models';

export interface Label {
  label: string;
  tone: 'blue' | 'green' | 'grey' | 'red' | 'amber';
}

export const ROLE_LABELS: Record<UserRole, string> = {
  platform_admin: 'Владелец сервиса',
  admin: 'Администратор',
  warehouse_manager: 'Ответственный за склад',
  seller: 'Продавец',
};

export const RESERVATION_STATUS: Record<ReservationStatus, Label> = {
  pending: { label: 'Ждёт решения', tone: 'amber' },
  approved: { label: 'В резерве', tone: 'blue' },
  rejected: { label: 'Отклонён', tone: 'red' },
  cancelled: { label: 'Снят с резерва', tone: 'grey' },
  written_off: { label: 'Списан', tone: 'green' },
};

export const DELIVERY_STATUS: Record<DeliveryStatus, Label> = {
  not_needed: { label: 'Без доставки', tone: 'grey' },
  pending: { label: 'Ожидает отправки', tone: 'amber' },
  in_transit: { label: 'В пути', tone: 'blue' },
  delivered: { label: 'Доставлен', tone: 'green' },
};

export const PURCHASE_STATUS: Record<PurchaseStatus, Label> = {
  pending: { label: 'Ждёт решения', tone: 'amber' },
  approved: { label: 'Одобрен', tone: 'blue' },
  rejected: { label: 'Отклонён', tone: 'red' },
  ordered: { label: 'Заказан', tone: 'blue' },
  received: { label: 'Получен', tone: 'green' },
  cancelled: { label: 'Отменён', tone: 'grey' },
};

/** Подпись кнопки перехода закупа в статус */
export const PURCHASE_ACTION: Record<PurchaseStatus, string> = {
  pending: '',
  approved: 'Одобрить',
  rejected: 'Отклонить',
  ordered: 'Заказан',
  received: 'Получен',
  cancelled: 'Отменить',
};

export const MOVEMENT_TYPE: Record<MovementType, Label> = {
  receipt: { label: 'Приход', tone: 'green' },
  adjustment: { label: 'Ручная корректировка', tone: 'grey' },
  reservation_write_off: { label: 'Списание резерва', tone: 'grey' },
  write_off: { label: 'Списание (брак)', tone: 'red' },
  transfer_out: { label: 'Отправка', tone: 'blue' },
  transfer_in: { label: 'Получение', tone: 'blue' },
};

export const UNITS: Record<string, string> = {
  pcs: 'шт',
  kg: 'кг',
  l: 'л',
  m: 'м',
  pack: 'уп',
};

export function unit(code: string | undefined | null): string {
  return code ? (UNITS[code] ?? code) : '';
}

const qtyFormat = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 3 });

/** "1200.500" → "1 200,5" */
export function qty(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—';
  const n = typeof value === 'number' ? value : Number(value);
  return Number.isFinite(n) ? qtyFormat.format(n) : String(value);
}

/** Телефон для показа: +7 701 123 45 67 */
export function phone(value: string): string {
  const m = /^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/.exec(value);
  return m ? `+7 ${m[1]} ${m[2]} ${m[3]} ${m[4]}` : value;
}
