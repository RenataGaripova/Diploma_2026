import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { DomainError } from '../../core/models';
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

  protected readonly username = signal('');
  protected readonly password = signal('');
  protected readonly submitting = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly hint = signal<string | null>(null);

  protected readonly canSubmit = computed(
    () => this.username().trim().length > 0 && this.password().length > 0 && !this.submitting(),
  );

  protected onInput(field: 'username' | 'password', event: Event) {
    const value = (event.target as HTMLInputElement).value;
    (field === 'username' ? this.username : this.password).set(value);
    this.error.set(null);
  }

  protected async submit(event: Event) {
    event.preventDefault();
    if (!this.canSubmit()) return;
    this.submitting.set(true);
    this.error.set(null);
    try {
      await this.auth.login(this.username(), this.password());
      await this.router.navigateByUrl('/');
    } catch (e) {
      this.error.set(e instanceof DomainError ? e.message : 'Could not reach the server. Try again');
    } finally {
      this.submitting.set(false);
    }
  }

  /** Пароли сбрасывает админ компании: самостоятельной регистрации в системе нет */
  protected forgotPassword() {
    this.hint.set('Ask your company administrator to reset your password');
  }
}
