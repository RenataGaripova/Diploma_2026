import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { AuthService } from '../../core/auth.service';
import { CurrentUser, Reservation } from '../../core/models';
import { ReservationCard } from './reservation-card';

const USER: CurrentUser = {
  id: 1, phone: '+77011234567', first_name: 'А', last_name: 'Б', job_title: '',
  role: 'warehouse_manager', company: 1, company_name: 'Т', warehouse: 1,
  warehouse_detail: { id: 1, name: 'Ц', city: 'Алматы' }, has_multiple_warehouses: true,
};

function reservation(extra: Partial<Reservation> = {}): Reservation {
  return {
    id: 7, status: 'pending', delivery_status: 'pending', quantity: '30.000', comment: '',
    review_comment: '', product: { id: 1, sku: 'KB-1', name: 'Кабель', unit: 'm', unit_display: 'm' },
    source_warehouse: { id: 1, name: 'Ц', city: 'Алматы' },
    destination_warehouse: { id: 2, name: 'А', city: 'Астана' },
    requested_by: { id: 3, full_name: 'Мария К.' }, reviewed_by: null, needs_delivery: true,
    is_awaiting_answer: false, source_available: '100.000', created_at: '2026-12-08T10:00:00Z',
    reviewed_at: null, shipped_at: null, delivered_at: null, closed_at: null,
    next_reminder_at: null, last_reminder_at: null, actions: ['approve', 'reject'], ...extra,
  };
}

describe('ReservationCard', () => {
  function render(r: Reservation, single = false) {
    TestBed.configureTestingModule({
      imports: [ReservationCard],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    TestBed.inject(AuthService).acceptSession({ access: 't', user: { ...USER, has_multiple_warehouses: !single } });
    const fixture = TestBed.createComponent(ReservationCard);
    fixture.componentRef.setInput('r', r);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  const buttons = (el: HTMLElement) =>
    Array.from(el.querySelectorAll('.row__side button')).map((b) => [b.textContent!.trim(), (b as HTMLButtonElement).disabled]);

  it('lets the manager approve when there is enough stock', () => {
    const el = render(reservation());
    expect(buttons(el)).toEqual([['Подтвердить', false], ['Отклонить', false]]);
    expect(el.textContent).toContain('хватает');
    expect(el.textContent).toContain('Алматы → Астана');
  });

  it('disables approve when stock is short', () => {
    const el = render(reservation({ source_available: '10.000' }));
    expect(buttons(el)[0]).toEqual(['Подтвердить', true]);
    expect(el.textContent).toContain('не хватает');
  });

  it('asks the seller whether the goods are still needed', () => {
    const el = render(reservation({ status: 'approved', is_awaiting_answer: true, actions: ['answer'] }));
    expect(buttons(el).map((b) => b[0])).toEqual(['Да, нужен', 'Нет, снять резерв']);
  });

  it('hides cities and delivery for a company with one warehouse', () => {
    const el = render(reservation({ needs_delivery: false, delivery_status: 'not_needed' }), true);
    expect(el.textContent).not.toContain('Алматы');
    expect(el.textContent).not.toContain('Без доставки');
  });
});
