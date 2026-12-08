/**
 * Доменные типы. Повторяют таблицы из 001_init.sql, чтобы замена
 * мок-API на реальный бэкенд не требовала переписывать компоненты.
 */

export type UserRole = 'platform_admin' | 'admin' | 'warehouse_manager' | 'seller';

export interface Warehouse {
  id: number;
  name: string;
  city: string;
}

export interface CurrentUser {
  id: number;
  firstName: string;
  lastName: string;
  role: UserRole;
  companyName: string;
  /** null у platform_admin и (необязательно) у admin */
  warehouse: Warehouse | null;
}

export interface Product {
  id: number;
  name: string;
  sku: string;
  unit: string;
}

/** Остаток одного товара на текущем складе */
export interface StockLine {
  productId: number;
  quantity: number;
  reservedQuantity: number;
}

export interface WarehouseSummary {
  /** позиций с ненулевым остатком */
  positions: number;
  quantity: number;
  reservedQuantity: number;
  pendingPurchaseRequests: number;
}

export type ReservationStatus = 'pending' | 'approved' | 'rejected' | 'cancelled' | 'written_off';

export interface ReservationRequest {
  id: number;
  product: Product;
  quantity: number;
  status: ReservationStatus;
  sourceWarehouse: Warehouse;
  destinationWarehouse: Warehouse;
  /** «Мария К.» */
  requestedByName: string;
  comment: string | null;
  createdAt: string;
}

export type DeliveryStatus = 'pending' | 'in_transit' | 'delivered';

export interface Transfer {
  /** id резерва, к которому привязана доставка */
  reservationId: number;
  product: Product;
  quantity: number;
  from: Warehouse;
  to: Warehouse;
  deliveryStatus: DeliveryStatus;
}

export type MovementType =
  | 'receipt'
  | 'adjustment'
  | 'reservation_write_off'
  | 'write_off'
  | 'transfer_out'
  | 'transfer_in';

export interface StockMovement {
  id: number;
  product: Product;
  type: MovementType;
  /** со знаком: + приход, − расход */
  quantity: number;
  createdAt: string;
  createdByName: string;
}

export interface DashboardData {
  summary: WarehouseSummary;
  stock: StockLine[];
  pendingReservations: ReservationRequest[];
  transfers: Transfer[];
  movements: StockMovement[];
  unreadNotifications: number;
}

/** Ошибка бизнес-правила с бэкенда (например, не хватает остатка) */
export class DomainError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'DomainError';
  }
}
