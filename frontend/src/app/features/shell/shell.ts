import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnDestroy, computed, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { filter } from 'rxjs';
import { AuthService } from '../../core/auth.service';
import { ROLE_LABELS } from '../../core/labels';
import { Notification, UserRole } from '../../core/models';
import { NotificationsStore } from '../../core/notifications.store';
import { Icon, IconName } from '../../shared/icon';
import { Toasts } from '../../shared/toasts';
import { Assistant } from '../assistant/assistant';

interface NavItem {
  label: string;
  icon: IconName;
  link: string;
  /** только если у компании больше одного склада */
  multi?: boolean;
}

interface NavGroup {
  title: string | null;
  items: NavItem[];
}

const NAV: Record<UserRole, NavGroup[]> = {
  warehouse_manager: [
    {
      title: null,
      items: [
        { label: 'Главная', icon: 'home', link: '/dashboard' },
        { label: 'Остатки склада', icon: 'box', link: '/stock' },
        { label: 'Приход товара', icon: 'download', link: '/receipts' },
      ],
    },
    {
      title: 'Запросы',
      items: [
        { label: 'Запросы на резерв', icon: 'message', link: '/reservation-requests' },
        { label: 'Резервы', icon: 'lock', link: '/reservations' },
        { label: 'Перемещения', icon: 'truck', link: '/transfers', multi: true },
        { label: 'Запросы на закуп', icon: 'cart', link: '/purchase-requests' },
      ],
    },
    {
      title: 'Учёт',
      items: [
        { label: 'Списание и корректировка', icon: 'sliders', link: '/write-offs' },
        { label: 'Журнал движений', icon: 'journal', link: '/movements' },
      ],
    },
  ],
  seller: [
    {
      title: null,
      items: [
        { label: 'Наличие товаров', icon: 'box', link: '/catalog' },
        { label: 'Мои резервы', icon: 'lock', link: '/reservations' },
        { label: 'Доставки ко мне', icon: 'truck', link: '/transfers', multi: true },
        { label: 'Запросы на закуп', icon: 'cart', link: '/purchase-requests' },
      ],
    },
  ],
  admin: [
    {
      title: null,
      items: [
        { label: 'Обзор', icon: 'chart', link: '/overview' },
        { label: 'Остатки', icon: 'box', link: '/stock' },
        { label: 'Резервы', icon: 'lock', link: '/reservations' },
        { label: 'Перемещения', icon: 'truck', link: '/transfers', multi: true },
        { label: 'Запросы на закуп', icon: 'cart', link: '/purchase-requests' },
        { label: 'Журнал движений', icon: 'journal', link: '/movements' },
      ],
    },
    {
      title: 'Компания',
      items: [
        { label: 'Сотрудники', icon: 'users', link: '/employees' },
        { label: 'Склады и города', icon: 'building', link: '/warehouses' },
        { label: 'История действий', icon: 'history', link: '/history' },
      ],
    },
  ],
  platform_admin: [
    { title: null, items: [{ label: 'Компании', icon: 'building', link: '/companies' }] },
  ],
};

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon, Toasts, Assistant, DatePipe],
  templateUrl: './shell.html',
  styleUrl: './shell.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(document:keydown.escape)': 'closeOverlays()' },
})
export class Shell implements OnDestroy {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  protected readonly notifications = inject(NotificationsStore);

  protected readonly user = this.auth.currentUser;
  protected readonly navOpen = signal(false);
  protected readonly menuOpen = signal(false);
  protected readonly bellOpen = signal(false);
  protected readonly assistantOpen = signal(false);
  protected readonly isEmployee = computed(() => this.auth.role() !== 'platform_admin');

  protected readonly initials = computed(() => {
    const u = this.user();
    return u ? ((u.first_name[0] ?? '') + (u.last_name[0] ?? '')).toUpperCase() : '';
  });
  protected readonly fullName = computed(() => {
    const u = this.user();
    return u ? `${u.first_name} ${u.last_name}` : '';
  });
  protected readonly roleLabel = computed(() => {
    const u = this.user();
    return u ? ROLE_LABELS[u.role] : '';
  });
  protected readonly brand = computed(() => this.user()?.company_name ?? 'SmartStock');
  protected readonly nav = computed<NavGroup[]>(() => {
    const role = this.auth.role();
    if (!role) return [];
    const single = this.auth.singleWarehouse();
    return NAV[role]
      .map((g) => ({ ...g, items: g.items.filter((i) => !(i.multi && single)) }))
      .filter((g) => g.items.length);
  });
  protected readonly canSearch = computed(() => this.isEmployee());

  constructor() {
    if (this.isEmployee()) this.notifications.start();
    // На мобильном закрываем меню после перехода
    this.router.events
      .pipe(filter((e) => e instanceof NavigationEnd), takeUntilDestroyed())
      .subscribe(() => this.closeOverlays());
  }

  ngOnDestroy(): void {
    this.notifications.stop();
  }

  protected search(event: Event, input: HTMLInputElement) {
    event.preventDefault();
    const q = input.value.trim();
    const target = this.auth.role() === 'seller' ? '/catalog' : '/stock';
    this.router.navigate([target], { queryParams: q ? { q } : {} });
  }

  protected toggleBell() {
    const open = !this.bellOpen();
    this.bellOpen.set(open);
    this.menuOpen.set(false);
    if (open) void this.notifications.load();
  }

  protected openNotification(n: Notification) {
    void this.notifications.markRead(n);
    this.bellOpen.set(false);
    if (n.reservation) {
      this.router.navigate(['/reservations'], { queryParams: { id: n.reservation } });
    } else if (n.purchase_request) {
      this.router.navigate(['/purchase-requests'], { queryParams: { id: n.purchase_request } });
    }
  }

  protected closeOverlays() {
    this.navOpen.set(false);
    this.menuOpen.set(false);
    this.bellOpen.set(false);
  }

  protected async logout() {
    this.notifications.stop();
    await this.auth.logout();
    await this.router.navigateByUrl('/login');
  }
}
