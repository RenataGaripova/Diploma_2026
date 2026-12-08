import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { filter } from 'rxjs';
import { AuthService } from '../../core/auth.service';
import { DashboardStore } from '../../core/dashboard.store';
import { Icon, IconName } from '../../shared/icon';

interface NavItem {
  label: string;
  icon: IconName;
  link: string;
  badge?: () => number;
}

interface NavGroup {
  title: string | null;
  items: NavItem[];
}

const ROLE_LABELS = {
  platform_admin: 'Владелец сервиса',
  admin: 'Администратор',
  warehouse_manager: 'Ответственный за склад',
  seller: 'Продавец',
} as const;

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon],
  templateUrl: './shell.html',
  styleUrl: './shell.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  // Один стор на всю оболочку: бейджи в меню и главная видят одни и те же данные
  providers: [DashboardStore],
  host: { '(document:keydown.escape)': 'closeOverlays()' },
})
export class Shell {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  protected readonly store = inject(DashboardStore);

  protected readonly user = this.auth.currentUser;
  protected readonly navOpen = signal(false);
  protected readonly menuOpen = signal(false);

  protected readonly initials = computed(() => {
    const u = this.user();
    return u ? (u.firstName[0] + u.lastName[0]).toUpperCase() : '';
  });
  protected readonly fullName = computed(() => {
    const u = this.user();
    return u ? `${u.firstName} ${u.lastName}` : '';
  });
  protected readonly roleLabel = computed(() => {
    const u = this.user();
    return u ? ROLE_LABELS[u.role] : '';
  });

  protected readonly nav: NavGroup[] = [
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
        { label: 'Запросы на резерв', icon: 'message', link: '/reservation-requests', badge: () => this.store.summary()?.pendingReservations ?? 0 },
        { label: 'Резервы', icon: 'lock', link: '/reservations' },
        { label: 'Перемещения', icon: 'truck', link: '/transfers', badge: () => this.store.transfersNeedingAction() },
      ],
    },
    {
      title: 'Учёт',
      items: [
        { label: 'Списание и корректировка', icon: 'sliders', link: '/write-offs' },
        { label: 'Журнал движений', icon: 'journal', link: '/movements' },
      ],
    },
  ];

  constructor() {
    this.store.load();
    // На мобильном закрываем меню после перехода
    this.router.events
      .pipe(filter((e) => e instanceof NavigationEnd), takeUntilDestroyed())
      .subscribe(() => this.closeOverlays());
  }

  protected search(event: Event, input: HTMLInputElement) {
    event.preventDefault();
    const q = input.value.trim();
    this.router.navigate(['/stock'], { queryParams: q ? { q } : {} });
  }

  protected closeOverlays() {
    this.navOpen.set(false);
    this.menuOpen.set(false);
  }

  protected logout() {
    this.auth.logout();
    this.router.navigateByUrl('/login');
  }
}
