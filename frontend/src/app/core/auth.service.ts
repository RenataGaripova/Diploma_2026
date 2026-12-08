import { HttpBackend, HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { API, toApiError } from './api';
import { CurrentUser, LoginResponse, UserRole } from './models';

/**
 * Вход по телефону.
 * Access-токен живёт только в памяти (не в localStorage — защита от XSS),
 * refresh-токен — в HttpOnly-cookie, браузер сам отправляет его на /api/v1/auth/.
 * Обновление токена всегда одно на всё приложение: параллельные запросы
 * с 401 ждут один и тот же refresh, иначе ротация токенов выкинула бы
 * пользователя из системы.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  /** Запросы к auth мимо интерсептора: без Bearer и без повторов. */
  private readonly http = new HttpClient(inject(HttpBackend));

  private readonly user = signal<CurrentUser | null>(null);
  private accessToken: string | null = null;
  private refreshing: Promise<string> | null = null;

  readonly currentUser = this.user.asReadonly();
  readonly isLoggedIn = computed(() => this.user() !== null);
  readonly role = computed<UserRole | null>(() => this.user()?.role ?? null);
  /** У компании один склад: нет городов, межгородских резервов и доставки */
  readonly singleWarehouse = computed(() => {
    const u = this.user();
    return !!u && u.role !== 'platform_admin' && !u.has_multiple_warehouses;
  });

  get token(): string | null {
    return this.accessToken;
  }

  /** При старте: если cookie ещё живо, пользователь остаётся в системе. */
  async restore(): Promise<void> {
    try {
      await this.refresh();
      await this.reloadUser();
    } catch {
      this.clear();
    }
  }

  async login(phone: string, password: string): Promise<void> {
    try {
      const res = await firstValueFrom(
        this.http.post<LoginResponse>(`${API}/auth/login/`, { phone, password }, this.options()),
      );
      this.accessToken = res.access;
      this.user.set(res.user);
    } catch (error) {
      throw toApiError(error);
    }
  }

  /** Вход сразу после регистрации по приглашению. */
  acceptSession(res: LoginResponse): void {
    this.accessToken = res.access;
    this.user.set(res.user);
  }

  async reloadUser(): Promise<void> {
    const user = await firstValueFrom(
      this.http.get<CurrentUser>(`${API}/auth/me/`, {
        ...this.options(),
        headers: { ...this.options().headers, Authorization: `Bearer ${this.accessToken}` },
      }),
    );
    this.user.set(user);
  }

  /** Один refresh на всех. Бросает ошибку, если сессия закончилась. */
  refresh(): Promise<string> {
    this.refreshing ??= firstValueFrom(
      this.http.post<{ access: string }>(`${API}/auth/refresh/`, {}, this.options()),
    )
      .then((res) => {
        this.accessToken = res.access;
        return res.access;
      })
      .finally(() => (this.refreshing = null));
    return this.refreshing;
  }

  async logout(): Promise<void> {
    try {
      await firstValueFrom(this.http.post(`${API}/auth/logout/`, {}, this.options()));
    } catch {
      /* сессия и так закончилась */
    }
    this.clear();
  }

  /** Сессия истекла: забываем пользователя. */
  clear(): void {
    this.accessToken = null;
    this.user.set(null);
  }

  private options() {
    return { headers: { 'Accept-Language': 'ru' }, withCredentials: true };
  }
}
