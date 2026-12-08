import { Injectable, computed, signal } from '@angular/core';
import { CurrentUser, DomainError } from './models';

const STORAGE_KEY = 'sklad.session';

/**
 * Мок-аутентификация. В реальной версии login() идёт в POST /auth/login,
 * а токен хранится в httpOnly-cookie (не в localStorage — XSS).
 * Здесь в sessionStorage лежит только профиль для отображения.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly user = signal<CurrentUser | null>(this.restore());

  readonly currentUser = this.user.asReadonly();
  readonly isLoggedIn = computed(() => this.user() !== null);

  async login(username: string, password: string): Promise<void> {
    await new Promise((r) => setTimeout(r, 400));
    // Демо-доступ: demo / demo1234 (см. README)
    if (username.trim().toLowerCase() !== 'demo' || password !== 'demo1234') {
      throw new DomainError('Wrong username or password');
    }
    const user: CurrentUser = {
      id: 7,
      firstName: 'Айдар',
      lastName: 'Нурланов',
      role: 'warehouse_manager',
      companyName: 'ТОО «Альфа Трейд»',
      warehouse: { id: 1, name: 'Центральный', city: 'Алматы' },
    };
    this.user.set(user);
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(user));
    } catch {
      /* приватный режим браузера — просто не запоминаем */
    }
  }

  logout(): void {
    this.user.set(null);
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
  }

  private restore(): CurrentUser | null {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      return raw ? (JSON.parse(raw) as CurrentUser) : null;
    } catch {
      return null;
    }
  }
}
