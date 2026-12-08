import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { RESERVATION_STATUS } from '../../core/labels';
import { Page, Reservation, ReservationStatus, UserRole, WarehouseBrief } from '../../core/models';
import { Pager } from '../../shared/pager';
import { ReservationCard } from './reservation-card';

interface Tab {
  id: string;
  label: string;
  params: Record<string, string | string[]>;
  empty: string;
}

const TABS: Record<UserRole, Tab[]> = {
  warehouse_manager: [
    { id: 'review', label: 'На рассмотрении', params: { box: 'review' }, empty: 'Новых запросов нет. Когда продавец попросит резерв, он появится здесь' },
    { id: 'held', label: 'В резерве на складе', params: { box: 'held' }, empty: 'На складе нет зарезервированного товара' },
    { id: 'transfers', label: 'Перемещения', params: { box: 'transfers' }, empty: 'Перемещений нет' },
    { id: 'all', label: 'Все', params: {}, empty: 'Резервов пока нет' },
  ],
  seller: [
    { id: 'active', label: 'Активные', params: { status: ['pending', 'approved'] }, empty: 'Активных резервов нет. Зарезервируйте товар в разделе «Наличие товаров»' },
    { id: 'attention', label: 'Нужен ответ', params: { box: 'attention' }, empty: 'Ничего не ждёт вашего ответа' },
    { id: 'transfers', label: 'Доставки ко мне', params: { box: 'transfers' }, empty: 'Доставок нет' },
    { id: 'all', label: 'Все', params: {}, empty: 'Резервов пока нет' },
  ],
  admin: [
    { id: 'all', label: 'Все', params: {}, empty: 'Резервов пока нет' },
    { id: 'transfers', label: 'Перемещения', params: { box: 'transfers' }, empty: 'Перемещений нет' },
    { id: 'attention', label: 'Требуют внимания', params: { box: 'attention' }, empty: 'Всё в порядке' },
  ],
  platform_admin: [],
};

@Component({
  selector: 'app-reservations',
  imports: [ReservationCard, Pager, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">{{ title() }}</h1>
          <p class="page__sub">{{ subtitle() }}</p>
        </div>
        @if (role() === 'seller') {
          <div class="page__actions">
            <a class="btn btn--primary" routerLink="/catalog">Зарезервировать товар</a>
          </div>
        }
      </div>

      @if (pinned(); as p) {
        <section class="panel" aria-label="Выбранный резерв">
          <header class="panel__head">
            <h2 class="panel__title">Из уведомления</h2>
            <button type="button" class="link-btn" (click)="unpin()">Скрыть</button>
          </header>
          <app-reservation-card [r]="p" [highlight]="true" (changed)="onChanged($event)" />
        </section>
      }

      @if (tabs().length > 1 && !fixedBox()) {
        <nav class="tabs" aria-label="Разделы">
          @for (t of tabs(); track t.id) {
            <button type="button" [attr.aria-selected]="tab() === t.id" (click)="selectTab(t.id)">{{ t.label }}</button>
          }
        </nav>
      }

      <form class="filters" (submit)="$event.preventDefault(); reload(1)">
        <label class="label">Товар
          <input class="input" type="search" placeholder="Название или артикул" [value]="search()"
                 (input)="search.set($any($event.target).value)" (search)="reload(1)" />
        </label>
        @if (currentTab()?.id === 'all') {
          <label class="label">Статус
            <select class="select" (change)="status.set($any($event.target).value); reload(1)">
              <option value="">Любой</option>
              @for (s of statusList; track s) {
                <option [value]="s" [selected]="status() === s">{{ statusLabels[s].label }}</option>
              }
            </select>
          </label>
        }
        @if (role() === 'admin' && !single()) {
          <label class="label">Склад
            <select class="select" (change)="warehouse.set($any($event.target).value); reload(1)">
              <option value="">Все склады</option>
              @for (w of warehouses(); track w.id) {
                <option [value]="w.id">{{ w.city }} · {{ w.name }}</option>
              }
            </select>
          </label>
        }
        <button type="submit" class="btn btn--outline">Найти</button>
      </form>

      <section class="panel" [attr.aria-busy]="loading()">
        @if (error(); as e) {
          <div class="load-error" role="alert">
            <span>{{ e }}</span>
            <button type="button" class="btn btn--outline btn--sm" (click)="reload()">Повторить</button>
          </div>
        } @else {
          @for (r of items(); track r.id) {
            <app-reservation-card [r]="r" (changed)="onChanged($event)" />
          } @empty {
            <p class="panel__empty">{{ loading() ? 'Загружаем…' : currentTab()?.empty }}</p>
          }
          <app-pager [page]="page()" [count]="count()" (go)="reload($event)" />
        }
      </section>
    </div>
  `,
})
export class ReservationsPage {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);

  /** ?id= из уведомления */
  readonly id = input<string>();

  protected readonly role = computed(() => this.auth.role() ?? 'seller');
  protected readonly single = this.auth.singleWarehouse;
  protected readonly fixedBox = signal<string | null>(this.route.snapshot.data['box'] ?? null);
  protected readonly tabs = computed(() =>
    TABS[this.role()].filter((t) => !(t.id === 'transfers' && this.single())),
  );
  protected readonly tab = signal<string>('');
  protected readonly currentTab = computed(() => this.tabs().find((t) => t.id === this.tab()));
  protected readonly items = signal<Reservation[]>([]);
  protected readonly count = signal(0);
  protected readonly page = signal(1);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly search = signal('');
  protected readonly status = signal('');
  protected readonly warehouse = signal('');
  protected readonly warehouses = signal<WarehouseBrief[]>([]);
  protected readonly pinned = signal<Reservation | null>(null);
  protected readonly statusList = Object.keys(RESERVATION_STATUS) as ReservationStatus[];
  protected readonly statusLabels = RESERVATION_STATUS;

  protected readonly title = computed(() => {
    const box = this.fixedBox();
    if (box === 'review') return 'Запросы на резерв';
    if (box === 'transfers') return this.role() === 'seller' ? 'Доставки ко мне' : 'Перемещения';
    return this.role() === 'seller' ? 'Мои резервы' : 'Резервы';
  });
  protected readonly subtitle = computed(() => {
    switch (this.role()) {
      case 'warehouse_manager':
        return 'Подтверждайте запросы, отправляйте и принимайте товар, снимайте и списывайте резервы своего склада';
      case 'seller':
        return 'Через 7 дней после подтверждения спросим, нужен ли ещё товар';
      default:
        return 'Все резервы компании по всем складам';
    }
  });

  constructor() {
    const box = this.fixedBox();
    this.tab.set(box ?? this.tabs()[0]?.id ?? 'all');
    if (this.role() === 'admin') {
      void this.api.get<WarehouseBrief[]>('/warehouses/').then((w) => this.warehouses.set(w)).catch(() => {});
    }
    void this.reload(1);
    effect(() => {
      const id = this.id();
      untracked(() => void this.loadPinned(id));
    });
  }

  protected selectTab(id: string): void {
    this.tab.set(id);
    this.status.set('');
    void this.reload(1);
  }

  async reload(page = this.page()): Promise<void> {
    this.loading.set(true);
    this.error.set(null);
    try {
      const tab = this.currentTab();
      const params: Record<string, string | number | string[]> = {
        ...(tab?.params ?? (this.fixedBox() ? { box: this.fixedBox()! } : {})),
        page,
      };
      if (this.search().trim()) params['search'] = this.search().trim();
      if (this.status()) params['status'] = [this.status()];
      if (this.warehouse()) params['warehouse'] = this.warehouse();
      const res = await this.api.get<Page<Reservation>>('/reservations/', params);
      this.items.set(res.results);
      this.count.set(res.count);
      this.page.set(page);
    } catch (e) {
      this.error.set(e instanceof ApiError ? e.message : 'Не удалось загрузить резервы');
    } finally {
      this.loading.set(false);
    }
  }

  private async loadPinned(id: string | undefined): Promise<void> {
    if (!id || !/^\d+$/.test(id)) {
      this.pinned.set(null);
      return;
    }
    try {
      this.pinned.set(await this.api.get<Reservation>(`/reservations/${id}/`));
    } catch {
      this.pinned.set(null);
    }
  }

  protected unpin(): void {
    this.router.navigate([], { queryParams: {} });
  }

  protected onChanged(r: Reservation): void {
    if (this.pinned()?.id === r.id) void this.loadPinned(String(r.id));
    void this.reload();
  }
}
