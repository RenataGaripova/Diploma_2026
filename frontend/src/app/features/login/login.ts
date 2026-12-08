import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { ApiError } from '../../core/api';
import { homeFor } from '../../core/auth.guard';
import { AuthService } from '../../core/auth.service';
import { Icon } from '../../shared/icon';

@Component({
  selector: 'app-login',
  imports: [Icon],
  templateUrl: './login.html',
  styleUrl: './login.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Login {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  protected readonly phone = signal('');
  protected readonly password = signal('');
  protected readonly submitting = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly hint = signal<string | null>(null);

  /** В номере должно быть хотя бы 10 цифр */
  protected readonly canSubmit = computed(
    () => this.phone().replace(/\D/g, '').length >= 10 && this.password().length > 0 && !this.submitting(),
  );

  protected onInput(field: 'phone' | 'password', event: Event) {
    const value = (event.target as HTMLInputElement).value;
    (field === 'phone' ? this.phone : this.password).set(value);
    this.error.set(null);
  }

  protected async submit(event: Event) {
    event.preventDefault();
    if (!this.canSubmit()) return;
    this.submitting.set(true);
    this.error.set(null);
    try {
      await this.auth.login(this.phone(), this.password());
      await this.router.navigateByUrl(homeFor(this.auth.role()));
    } catch (e) {
      const message = e instanceof ApiError ? e.message : '';
      this.error.set(
        message === 'Invalid phone number or password.' || (e instanceof ApiError && e.status === 400)
          ? 'Неверный номер телефона или пароль'
          : message || 'Не удалось связаться с сервером. Попробуйте ещё раз',
      );
    } finally {
      this.submitting.set(false);
    }
  }

  /** Пароли сбрасывает админ компании: самостоятельной регистрации в системе нет */
  protected forgotPassword() {
    this.hint.set('Попросите администратора компании задать вам временный пароль');
  }
}
