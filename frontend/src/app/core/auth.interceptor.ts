import { HttpErrorResponse, HttpInterceptorFn, HttpRequest } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, from, switchMap, throwError } from 'rxjs';
import { API } from './api';
import { AuthService } from './auth.service';

function withToken(req: HttpRequest<unknown>, token: string | null) {
  return req.clone({
    setHeaders: {
      'Accept-Language': 'ru',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
}

/**
 * Добавляет токен к запросам API. На 401 один раз обновляет токен
 * (общий refresh для всех запросов) и повторяет запрос; если сессия
 * закончилась — отправляет на страницу входа.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  if (!req.url.startsWith(API)) return next(req);
  const auth = inject(AuthService);
  const router = inject(Router);

  return next(withToken(req, auth.token)).pipe(
    catchError((error: unknown) => {
      if (!(error instanceof HttpErrorResponse) || error.status !== 401 || !auth.isLoggedIn()) {
        return throwError(() => error);
      }
      return from(auth.refresh()).pipe(
        catchError(() => {
          auth.clear();
          router.navigateByUrl('/login');
          return throwError(() => error);
        }),
        switchMap((token) => next(withToken(req, token))),
      );
    }),
  );
};
