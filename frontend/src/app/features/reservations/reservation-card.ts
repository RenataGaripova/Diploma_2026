import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject, input, output, signal } from '@angular/core';
import { AuthService } from '../../core/auth.service';
import { DELIVERY_STATUS, RESERVATION_STATUS, qty, unit } from '../../core/labels';
import { Reservation, ReservationAction } from '../../core/models';
import { ACTION_LABELS, ReservationActions } from '../../core/reservation-actions';
import { Dialog } from '../../shared/dialog';

type Commented = 'reject' | 'release' | 'write_off';

/** Одна строка резерва: что, сколько, откуда-куда, статусы и кнопки своей роли. */
@Component({
  selector: 'app-reservation-card',
  imports: [DatePipe, Dialog],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <article class="row" [class.row--hl]="highlight()">
      <div class="row__main">
        <h3 class="row__title">#{{ r().id }} · {{ r().product.name }} · {{ q(r().quantity) }} {{ u(r().product.unit) }}</h3>
        <p class="row__meta">
          Арт. {{ r().product.sku }}
          @if (!single()) {
            · {{ r().source_warehouse.city }}@if (r().needs_delivery) { → {{ r().destination_warehouse.city }} }
          }
          · {{ r().requested_by.full_name }} · {{ r().created_at | date: 'd MMM, HH:mm' }}
        </p>
        @if (r().status === 'pending' && r().actions.includes('approve')) {
          @if (enough()) {
            <p class="avail avail--ok">Доступно {{ q(r().source_available) }} {{ u(r().product.unit) }} — хватает</p>
          } @else {
            <p class="avail avail--short">Доступно {{ q(r().source_available) }} {{ u(r().product.unit) }} — не хватает</p>
          }
        }
        @if (r().comment) { <p class="row__meta">Комментарий: {{ r().comment }}</p> }
        @if (r().review_comment) { <p class="row__meta">Ответ склада: {{ r().review_comment }}</p> }
        @if (r().is_awaiting_answer) {
          <p class="ask" role="status">Товар ещё нужен? Ответьте, иначе вопрос повторится завтра.</p>
        }
        <div class="chips">
          <span class="chip chip--{{ statuses[r().status].tone }}">{{ statuses[r().status].label }}</span>
          @if (r().needs_delivery && !single()) {
            <span class="chip chip--{{ deliveries[r().delivery_status].tone }}">{{ deliveries[r().delivery_status].label }}</span>
          }
        </div>
      </div>
      <div class="row__side">
        @for (a of r().actions; track a) {
          @switch (a) {
            @case ('answer') {
              <button type="button" class="btn btn--success btn--sm" [disabled]="busy()" (click)="answer(true)">Да, нужен</button>
              <button type="button" class="btn btn--outline btn--sm" [disabled]="busy()" (click)="answer(false)">Нет, снять резерв</button>
            }
            @case ('approve') {
              <button type="button" class="btn btn--success btn--sm" [disabled]="busy() || !enough()"
                      [attr.aria-busy]="busy()" (click)="run('approve')">{{ labels.approve }}</button>
            }
            @case ('receive') {
              <button type="button" class="btn btn--success btn--sm" [disabled]="busy()" (click)="run('receive')">{{ labels.receive }}</button>
            }
            @case ('ship') {
              <button type="button" class="btn btn--primary btn--sm" [disabled]="busy()" (click)="run('ship')">{{ labels.ship }}</button>
            }
            @default {
              <button type="button" class="btn btn--outline btn--sm" [disabled]="busy()" (click)="ask(a)">{{ labels[a] }}</button>
            }
          }
        }
      </div>
    </article>

    <app-dialog [title]="dialogTitle()" [open]="dialog() !== null" (closed)="dialog.set(null)">
      <form class="form" (submit)="confirm($event)">
        <p class="muted">{{ r().product.name }}, {{ q(r().quantity) }} {{ u(r().product.unit) }}. {{ dialogHint() }}</p>
        <label class="label">{{ dialog() === 'reject' ? 'Причина (увидит продавец)' : 'Комментарий' }}
          <textarea class="textarea" maxlength="1000" [value]="comment()" (input)="comment.set($any($event.target).value)"></textarea>
        </label>
        <div class="form-actions">
          <button type="submit" class="btn btn--primary" [disabled]="busy()">{{ dialog() ? labels[dialog()!] : '' }}</button>
          <button type="button" class="btn btn--outline" (click)="dialog.set(null)">Отмена</button>
        </div>
      </form>
    </app-dialog>
  `,
  styles: `
    :host { display: block; }
    :host + :host .row { border-top: 1px solid var(--c-border); }
    .row--hl { background: var(--c-warning-card); }
    .avail { margin: 0; font-size: 11px; font-weight: 500; }
    .avail--ok { color: var(--c-success-text); }
    .avail--short { color: var(--c-danger-text); }
    .ask { margin: 0; font-size: 11.5px; font-weight: 600; color: var(--c-warning-text); }
  `,
})
export class ReservationCard {
  private readonly actions = inject(ReservationActions);
  private readonly auth = inject(AuthService);
  readonly r = input.required<Reservation>();
  readonly highlight = input(false);
  readonly changed = output<Reservation>();

  protected readonly busy = signal(false);
  protected readonly dialog = signal<Commented | null>(null);
  protected readonly comment = signal('');
  protected readonly single = this.auth.singleWarehouse;
  protected readonly statuses = RESERVATION_STATUS;
  protected readonly deliveries = DELIVERY_STATUS;
  protected readonly labels = ACTION_LABELS;
  protected readonly q = qty;
  protected readonly u = unit;

  protected readonly enough = computed(() => Number(this.r().source_available) >= Number(this.r().quantity));
  protected readonly dialogTitle = computed(() => {
    const d = this.dialog();
    return d === 'reject' ? 'Отклонить запрос' : d === 'release' ? 'Снять резерв' : 'Списать резерв';
  });
  protected readonly dialogHint = computed(() => {
    const d = this.dialog();
    if (d === 'release') return 'Товар снова станет доступен для других.';
    if (d === 'write_off') return 'Товар ушёл со склада: остаток уменьшится.';
    return '';
  });

  protected ask(action: ReservationAction): void {
    this.comment.set('');
    this.dialog.set(action as Commented);
  }

  protected async confirm(event: Event): Promise<void> {
    event.preventDefault();
    const action = this.dialog();
    if (!action) return;
    await this.run(action, this.comment().trim());
    this.dialog.set(null);
  }

  protected async run(action: Exclude<ReservationAction, 'answer'>, comment = ''): Promise<void> {
    this.busy.set(true);
    try {
      const fresh = await this.actions.run(this.r(), action, comment);
      // даже при ошибке список надо обновить: запрос мог обработать другой сотрудник
      this.changed.emit(fresh ?? this.r());
    } finally {
      this.busy.set(false);
    }
  }

  protected async answer(stillNeeded: boolean): Promise<void> {
    this.busy.set(true);
    try {
      const fresh = await this.actions.answer(this.r(), stillNeeded);
      this.changed.emit(fresh ?? this.r());
    } finally {
      this.busy.set(false);
    }
  }
}
