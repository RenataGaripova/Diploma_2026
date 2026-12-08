import { Injectable } from '@angular/core';
import {
  DashboardData,
  DomainError,
  Product,
  StockMovement,
  Transfer,
  Warehouse,
} from './models';

/**
 * Контракт с бэкендом. Компоненты и стор знают только про этот класс.
 * Реальная реализация (HttpClient → FastAPI) подключается в app.config.ts:
 *   { provide: WarehouseApi, useClass: HttpWarehouseApi }
 *
 * Важно: компания и склад определяются на сервере по токену.
 * Поэтому ни один метод не принимает company_id или warehouse_id.
 */
export abstract class WarehouseApi {
  abstract getDashboard(): Promise<DashboardData>;
  abstract approveReservation(id: number): Promise<void>;
  abstract rejectReservation(id: number, comment?: string): Promise<void>;
  /** Возвращает созданное движение (transfer_out) */
  abstract markTransferShipped(reservationId: number): Promise<StockMovement>;
  /** Возвращает созданное движение (transfer_in) */
  abstract confirmTransferReceived(reservationId: number): Promise<StockMovement>;
}

// ---------------------------------------------------------------------------
// Мок для разработки интерфейса без бэкенда
// ---------------------------------------------------------------------------

const W = {
  almaty: { id: 1, name: 'Центральный', city: 'Алматы' },
  astana: { id: 2, name: 'Астана-1', city: 'Астана' },
  karaganda: { id: 3, name: 'Караганда', city: 'Караганда' },
  shymkent: { id: 4, name: 'Шымкент', city: 'Шымкент' },
} satisfies Record<string, Warehouse>;

const P = {
  cable: { id: 1, name: 'Кабель ВВГнг 3×2,5', sku: 'KB-0325', unit: 'м' },
  breaker: { id: 2, name: 'Автомат ABB 16А', sku: 'AB-0016', unit: 'шт' },
  socket: { id: 3, name: 'Розетка Legrand, белая', sku: 'LG-2201', unit: 'шт' },
  lamp: { id: 4, name: 'Лампа LED 12 Вт', sku: 'LD-0012', unit: 'шт' },
  shield: { id: 5, name: 'Щиток ЩРН-12', sku: 'SH-0012', unit: 'шт' },
  bulb: { id: 6, name: 'Лампа LED 9 Вт', sku: 'LD-0009', unit: 'шт' },
  tape: { id: 7, name: 'Изолента ПВХ, синяя', sku: 'IZ-0019', unit: 'шт' },
} satisfies Record<string, Product>;

function at(daysAgo: number, hours: number, minutes: number): string {
  const d = new Date();
  d.setDate(d.getDate() - daysAgo);
  d.setHours(hours, minutes, 0, 0);
  return d.toISOString();
}

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));
const clone = <T>(v: T): T => structuredClone(v);

@Injectable()
export class MockWarehouseApi extends WarehouseApi {
  private nextMovementId = 100;

  private data: DashboardData = {
    summary: {
      positions: 248,
      quantity: 12480,
      reservedQuantity: 1340,
      pendingPurchaseRequests: 3,
    },
    stock: [
      { productId: P.cable.id, quantity: 900, reservedQuantity: 420 },
      { productId: P.breaker.id, quantity: 140, reservedQuantity: 116 },
      { productId: P.socket.id, quantity: 400, reservedQuantity: 90 },
      { productId: P.bulb.id, quantity: 300, reservedQuantity: 0 },
      { productId: P.tape.id, quantity: 60, reservedQuantity: 0 },
    ],
    pendingReservations: [
      {
        id: 31, product: P.cable, quantity: 120, status: 'pending',
        sourceWarehouse: W.almaty, destinationWarehouse: W.astana,
        requestedByName: 'Мария К.', comment: null, createdAt: at(0, 9, 12),
      },
      {
        id: 32, product: P.breaker, quantity: 60, status: 'pending',
        sourceWarehouse: W.almaty, destinationWarehouse: W.almaty,
        requestedByName: 'Данияр С.', comment: null, createdAt: at(0, 9, 40),
      },
      {
        id: 33, product: P.socket, quantity: 40, status: 'pending',
        sourceWarehouse: W.almaty, destinationWarehouse: W.shymkent,
        requestedByName: 'Алия Т.', comment: null, createdAt: at(0, 10, 2),
      },
      {
        id: 34, product: P.bulb, quantity: 50, status: 'pending',
        sourceWarehouse: W.almaty, destinationWarehouse: W.almaty,
        requestedByName: 'Данияр С.', comment: null, createdAt: at(0, 10, 30),
      },
      {
        id: 35, product: P.tape, quantity: 20, status: 'pending',
        sourceWarehouse: W.almaty, destinationWarehouse: W.karaganda,
        requestedByName: 'Ерлан Б.', comment: null, createdAt: at(0, 11, 5),
      },
    ],
    transfers: [
      { reservationId: 21, product: P.cable, quantity: 120, from: W.almaty, to: W.astana, deliveryStatus: 'pending' },
      { reservationId: 22, product: P.shield, quantity: 15, from: W.karaganda, to: W.almaty, deliveryStatus: 'in_transit' },
      { reservationId: 23, product: P.lamp, quantity: 200, from: W.almaty, to: W.shymkent, deliveryStatus: 'delivered' },
    ],
    movements: [
      { id: 4, product: P.lamp, type: 'transfer_out', quantity: -200, createdAt: at(0, 11, 42), createdByName: 'Айдар Нурланов' },
      { id: 3, product: P.cable, type: 'receipt', quantity: 500, createdAt: at(0, 10, 15), createdByName: 'Айдар Нурланов' },
      { id: 2, product: P.socket, type: 'adjustment', quantity: -3, createdAt: at(1, 17, 30), createdByName: 'Айдар Нурланов' },
      { id: 1, product: P.breaker, type: 'write_off', quantity: -4, createdAt: at(1, 15, 5), createdByName: 'Айдар Нурланов' },
    ],
    unreadNotifications: 2,
  };

  async getDashboard(): Promise<DashboardData> {
    await delay(250);
    return clone(this.data);
  }

  async approveReservation(id: number): Promise<void> {
    await delay(350);
    const req = this.findPending(id);
    const line = this.data.stock.find((s) => s.productId === req.product.id);
    const available = line ? line.quantity - line.reservedQuantity : 0;
    // То же правило, что и в БД: нельзя подтвердить больше свободного остатка
    if (!line || available < req.quantity) {
      throw new DomainError(
        `Недостаточно свободного остатка: доступно ${available} ${req.product.unit}, запрошено ${req.quantity}`,
      );
    }
    line.reservedQuantity += req.quantity;
    this.data.summary.reservedQuantity += req.quantity;
    this.removePending(id);
    if (req.destinationWarehouse.id !== req.sourceWarehouse.id) {
      this.data.transfers.unshift({
        reservationId: req.id, product: req.product, quantity: req.quantity,
        from: req.sourceWarehouse, to: req.destinationWarehouse, deliveryStatus: 'pending',
      });
    }
  }

  async rejectReservation(id: number): Promise<void> {
    await delay(300);
    this.findPending(id);
    this.removePending(id);
  }

  async markTransferShipped(reservationId: number): Promise<StockMovement> {
    await delay(350);
    const t = this.findTransfer(reservationId, 'pending');
    // Товар уходит со склада вместе со своим резервом
    this.data.summary.quantity -= t.quantity;
    this.data.summary.reservedQuantity -= t.quantity;
    const line = this.data.stock.find((s) => s.productId === t.product.id);
    if (line) {
      line.quantity -= t.quantity;
      line.reservedQuantity = Math.max(0, line.reservedQuantity - t.quantity);
    }
    t.deliveryStatus = 'in_transit';
    return this.addMovement(t, 'transfer_out', -t.quantity);
  }

  async confirmTransferReceived(reservationId: number): Promise<StockMovement> {
    await delay(350);
    const t = this.findTransfer(reservationId, 'in_transit');
    // На складе назначения товар приходит уже зарезервированным за продавцом
    this.data.summary.quantity += t.quantity;
    this.data.summary.reservedQuantity += t.quantity;
    t.deliveryStatus = 'delivered';
    return this.addMovement(t, 'transfer_in', t.quantity);
  }

  private addMovement(t: Transfer, type: StockMovement['type'], quantity: number): StockMovement {
    const m: StockMovement = {
      id: this.nextMovementId++, product: t.product, type, quantity,
      createdAt: new Date().toISOString(), createdByName: 'Айдар Нурланов',
    };
    this.data.movements.unshift(m);
    return clone(m);
  }

  private findPending(id: number) {
    const req = this.data.pendingReservations.find((r) => r.id === id);
    if (!req) throw new DomainError('Запрос уже обработан другим сотрудником');
    return req;
  }

  private removePending(id: number) {
    this.data.pendingReservations = this.data.pendingReservations.filter((r) => r.id !== id);
  }

  private findTransfer(id: number, expected: Transfer['deliveryStatus']) {
    const t = this.data.transfers.find((x) => x.reservationId === id);
    if (!t || t.deliveryStatus !== expected) {
      throw new DomainError('Статус перемещения уже изменён. Обновите страницу');
    }
    return t;
  }
}
