import { HttpClient } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, input, signal } from '@angular/core';
import { Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { API, toApiError } from '../../core/api';
import { homeFor } from '../../core/auth.guard';
import { AuthService } from '../../core/auth.service';
import { ROLE_LABELS, phone } from '../../core/labels';
import { InvitationPreview, LoginResponse } from '../../core/models';

/**
 * Регистрация по ссылке-приглашению /invite/:token.
 * Компания, роль, склад и телефон берутся только из приглашения на сервере.
 */
@Component({
  selector: 'app-invite',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './invite.html',
  styleUrl: './invite.scss',
})
export class Invite implements OnInit {
  private readonly http = inject(HttpClient);
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly token = input.required<string>();

  protected readonly preview = signal<InvitationPreview | null>(null);
  protected readonly state = signal<'loading' | 'ready' | 'invalid'>('loading');
  protected readonly submitting = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly fields = signal<Record<string, string>>({});
  protected readonly roles = ROLE_LABELS;
  protected readonly phone = phone;

  protected form = { first_name: '', last_name: '', password: '', password_confirm: '' };

  async ngOnInit(): Promise<void> {
    try {
      const preview = await firstValueFrom(
        this.http.post<InvitationPreview>(`${API}/invitations/check/`, { token: this.token() }),
      );
      this.preview.set(preview);
      this.state.set('ready');
    } catch {
      this.state.set('invalid');
    }
  }

  protected set(field: keyof typeof this.form, event: Event): void {
    this.form[field] = (event.target as HTMLInputElement).value;
    this.fields.update((f) => ({ ...f, [field]: '' }));
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    this.error.set(null);
    const local: Record<string, string> = {};
    if (!this.form.first_name.trim()) local['first_name'] = 'Введите имя';
    if (!this.form.last_name.trim()) local['last_name'] = 'Введите фамилию';
    if (this.form.password.length < 8) local['password'] = 'Не короче 8 символов';
    if (this.form.password !== this.form.password_confirm) local['password_confirm'] = 'Пароли не совпадают';
    this.fields.set(local);
    if (Object.keys(local).length) return;

    this.submitting.set(true);
    try {
      const res = await firstValueFrom(
        this.http.post<LoginResponse>(
          `${API}/invitations/accept/`,
          { token: this.token(), ...this.form },
          { withCredentials: true },
        ),
      );
      this.auth.acceptSession(res);
      await this.router.navigateByUrl(homeFor(res.user.role));
    } catch (e) {
      const error = toApiError(e);
      if (error.status === 404) this.state.set('invalid');
      this.fields.set(error.fields);
      this.error.set(Object.keys(error.fields).length ? null : error.message);
    } finally {
      this.submitting.set(false);
    }
  }
}
