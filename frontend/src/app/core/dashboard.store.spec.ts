import { TestBed } from '@angular/core/testing';
import { DashboardStore } from './dashboard.store';
import { MockWarehouseApi, WarehouseApi } from './warehouse-api';
import { AuthService } from './auth.service';

describe('DashboardStore', () => {
  let store: DashboardStore;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [DashboardStore, { provide: WarehouseApi, useClass: MockWarehouseApi }],
    });
    sessionStorage.clear();
    await TestBed.inject(AuthService).login('demo', 'demo1234');
    store = TestBed.inject(DashboardStore);
    await store.load();
  });

  it('marks a request as not enough when available stock is below the requested amount', () => {
    const breaker = store.reservations().find((r) => r.product.sku === 'AB-0016')!;
    expect(breaker.available).toBe(24);
    expect(breaker.enough).toBe(false);
    expect(breaker.shortage).toBe(36);
  });

  it('moves quantity into reserve on approve and keeps available = physical - reserved', async () => {
    const cable = store.reservations().find((r) => r.product.sku === 'KB-0325')!;
    await store.approve(cable);
    const s = store.summary()!;
    expect(s.reservedQuantity).toBe(1340 + 120);
    expect(s.available).toBe(s.quantity - s.reservedQuantity);
    expect(store.reservations().some((r) => r.id === cable.id)).toBe(false);
  });

  it('refuses to approve when stock is short, even if the button is bypassed', async () => {
    const breaker = store.reservations().find((r) => r.product.sku === 'AB-0016')!;
    await store.approve(breaker);
    expect(store.toast()?.kind).toBe('error');
    expect(store.summary()!.reservedQuantity).toBe(1340);
  });

  it('offers ship only to the sending warehouse and receive only to the receiving one', () => {
    const [toAstana, fromKaraganda, delivered] = store.transfers();
    expect(toAstana.action).toBe('ship');
    expect(fromKaraganda.action).toBe('receive');
    expect(delivered.action).toBeNull();
  });
});
