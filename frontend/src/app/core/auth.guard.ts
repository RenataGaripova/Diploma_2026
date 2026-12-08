import { inject } from '@angular/core';
import { CanMatchFn, Route, Router } from '@angular/router';
import { AuthService } from './auth.service';
import { UserRole } from './models';

/** Пускает в приложение только вошедших */
export const authGuard: CanMatchFn = () => {
  const auth = inject(AuthService);
  return auth.isLoggedIn() || inject(Router).createUrlTree(['/login']);
};

/** Не показывает страницу входа тому, кто уже вошёл */
export const guestGuard: CanMatchFn = () => {
  const auth = inject(AuthService);
  return !auth.isLoggedIn() || inject(Router).createUrlTree(['/']);
};

/** Раздел только для ролей из route.data.roles (сервер всё равно проверит сам) */
export const roleGuard: CanMatchFn = (route: Route) => {
  const auth = inject(AuthService);
  const roles = (route.data?.['roles'] ?? []) as UserRole[];
  const role = auth.role();
  return (!!role && roles.includes(role)) || inject(Router).createUrlTree(['/']);
};

/** Стартовая страница своей роли */
export function homeFor(role: UserRole | null): string {
  switch (role) {
    case 'platform_admin':
      return '/companies';
    case 'admin':
      return '/overview';
    case 'seller':
      return '/catalog';
    default:
      return '/dashboard';
  }
}

export const homeRedirect: CanMatchFn = () => {
  const auth = inject(AuthService);
  return inject(Router).createUrlTree([homeFor(auth.role())]);
};
