import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Api, ApiError } from '../../core/api';
import { Company } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { Dialog } from '../../shared/dialog';
import { Icon } from '../../shared/icon';

/** Владелец сервиса: компании, первый администратор по ссылке, подключение и отключение. */
@Component({
  selector: 'app-companies',
  imports: [Dialog, DatePipe, Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Компании</h1>
          <p class="page__sub">Создайте компанию — получите ссылку для её первого администратора</p>
        </div>
        <div class="page__actions">
          <button type="button" class="btn btn--primary" (click)="openCreate()"><app-icon name="plus" /> Новая компания</button>
        </div>
      </div>
      <section class="panel" [attr.aria-busy]="loading()">
        <div class="table-wrap">
          <table class="table table--stack">
            <thead><tr><th>Компания</th><th class="num">Складов</th><th class="num">Сотрудников</th><th>Администраторы</th><th>Статус</th><th class="actions"></th></tr></thead>
            <tbody>
              @for (c of items(); track c.id) {
                <tr>
                  <td class="wide"><strong>{{ c.name }}</strong><br /><span class="muted">с {{ c.created_at | date: 'd MMM yyyy' }}</span></td>
                  <td class="num" data-label="Складов">{{ c.warehouses_count }}</td>
                  <td class="num" data-label="Сотрудников">{{ c.employees_count }}</td>
                  <td class="wide" data-label="Администраторы">
                    @for (a of c.admins; track a.id) {
                      {{ a.full_name }} <button type="button" class="link-btn" (click)="openReset(c, a.id, a.full_name)">пароль</button><br />
                    } @empty { <span class="muted">ещё не зарегистрирован</span> }
                  </td>
                  <td data-label="Статус"><span class="chip chip--{{ c.is_active ? 'green' : 'grey' }}">{{ c.is_active ? 'Подключена' : 'Отключена' }}</span></td>
                  <td class="actions">
                    <button type="button" class="btn btn--outline btn--sm" (click)="openInvite(c)">Пригласить админа</button>
                    <button type="button" class="btn btn--outline btn--sm" (click)="toggle(c)">{{ c.is_active ? 'Отключить' : 'Подключить' }}</button>
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="6" class="table__empty">{{ loading() ? 'Загружаем…' : 'Компаний пока нет' }}</td></tr>
              }
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <app-dialog [title]="target() ? 'Админ для «' + target()!.name + '»' : 'Новая компания'" [open]="dialog()" (closed)="dialog.set(false)">
      @if (link(); as url) {
        <div class="form">
          <p class="note">Ссылка показывается один раз. Отправьте её администратору компании.</p>
          <div class="copy-box">
            <input class="input" readonly [value]="url" aria-label="Ссылка-приглашение" (focus)="$any($event.target).select()" />
            <button type="button" class="btn btn--primary" (click)="copy(url)">Копировать</button>
          </div>
          <button type="button" class="btn btn--outline" (click)="dialog.set(false)">Готово</button>
        </div>
      } @else {
        <form class="form" (submit)="submit($event)" novalidate>
          @if (!target()) {
            <label class="label">Название компании
              <input class="input" maxlength="128" [value]="name()" (input)="name.set($any($event.target).value)"
                     [attr.aria-invalid]="!!errors()['name'] || null" />
              @if (errors()['name']; as m) { <span class="field-error">{{ m }}</span> }
            </label>
          }
          <label class="label">Телефон администратора
            <input class="input" type="tel" placeholder="+7 701 123 45 67" [value]="adminPhone()"
                   (input)="adminPhone.set($any($event.target).value)" [attr.aria-invalid]="!!errors()['phone'] || null" />
            @if (errors()['phone']; as m) { <span class="field-error">{{ m }}</span> }
          </label>
          <div class="form-actions">
            <button type="submit" class="btn btn--primary" [disabled]="saving()">Создать ссылку</button>
            <button type="button" class="btn btn--outline" (click)="dialog.set(false)">Отмена</button>
          </div>
        </form>
      }
    </app-dialog>

    <app-dialog title="Временный пароль администратора" [open]="reset() !== null" (closed)="reset.set(null)">
      @if (reset(); as r) {
        <form class="form" (submit)="savePassword($event)" novalidate>
          <p class="muted">{{ r.name }} войдёт с этим паролем.</p>
          <label class="label">Новый пароль
            <input class="input" autocomplete="off" [value]="password()" (input)="password.set($any($event.target).value)" />
            @if (errors()['password']; as m) { <span class="field-error">{{ m }}</span> }
          </label>
          <button type="submit" class="btn btn--primary">Задать</button>
        </form>
      }
    </app-dialog>
  `,
})
export class Companies {
  private readonly api = inject(Api);
  private readonly toast = inject(ToastService);
  protected readonly items = signal<Company[]>([]);
  protected readonly loading = signal(true);
  protected readonly dialog = signal(false);
  protected readonly target = signal<Company | null>(null);
  protected readonly name = signal('');
  protected readonly adminPhone = signal('');
  protected readonly errors = signal<Record<string, string>>({});
  protected readonly link = signal<string | null>(null);
  protected readonly saving = signal(false);
  protected readonly reset = signal<{ company: Company; admin: number; name: string } | null>(null);
  protected readonly password = signal('');

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      this.items.set(await this.api.get<Company[]>('/platform/companies/'));
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось загрузить компании');
    } finally {
      this.loading.set(false);
    }
  }

  protected openCreate(): void {
    this.target.set(null);
    this.open();
  }

  protected openInvite(c: Company): void {
    this.target.set(c);
    this.open();
  }

  private open(): void {
    this.name.set('');
    this.adminPhone.set('');
    this.errors.set({});
    this.link.set(null);
    this.dialog.set(true);
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    const errors: Record<string, string> = {};
    if (!this.target() && !this.name().trim()) errors['name'] = 'Введите название';
    if (this.adminPhone().replace(/\D/g, '').length < 10) errors['phone'] = 'Введите номер телефона';
    this.errors.set(errors);
    if (Object.keys(errors).length) return;
    this.saving.set(true);
    try {
      const t = this.target();
      const res = t
        ? await this.api.post<{ invite_url: string }>(`/platform/companies/${t.id}/invite-admin/`, { phone: this.adminPhone() })
        : await this.api.post<{ invite_url: string }>('/platform/companies/', { name: this.name().trim(), admin_phone: this.adminPhone() });
      this.link.set(res.invite_url);
      void this.load();
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      const fields = err?.fields ?? {};
      this.errors.set({
        name: fields['name'] ?? '',
        phone: fields['admin_phone'] ?? fields['phone'] ?? (Object.keys(fields).length ? '' : (err?.message ?? 'Не удалось')),
      });
    } finally {
      this.saving.set(false);
    }
  }

  protected async toggle(c: Company): Promise<void> {
    try {
      await this.api.post(`/platform/companies/${c.id}/${c.is_active ? 'deactivate' : 'activate'}/`);
      this.toast.success(c.is_active ? `«${c.name}» отключена: сотрудники не смогут войти` : `«${c.name}» подключена`);
      void this.load();
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось');
    }
  }

  protected openReset(company: Company, admin: number, name: string): void {
    this.password.set('');
    this.errors.set({});
    this.reset.set({ company, admin, name });
  }

  protected async savePassword(event: Event): Promise<void> {
    event.preventDefault();
    const r = this.reset();
    if (!r) return;
    try {
      await this.api.post(`/platform/companies/${r.company.id}/admins/${r.admin}/set-password/`, { password: this.password() });
      this.reset.set(null);
      this.toast.success('Пароль задан');
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      this.errors.set({ password: err?.fields['password'] ?? err?.message ?? 'Не удалось' });
    }
  }

  protected async copy(text: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(text);
      this.toast.success('Ссылка скопирована');
    } catch {
      this.toast.error('Скопируйте ссылку вручную');
    }
  }
}
