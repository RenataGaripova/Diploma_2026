import { Routes } from '@angular/router';
import { authGuard, guestGuard } from './core/auth.guard';

const page = (path: string, title: string) => ({
  path,
  title,
  loadComponent: () => import('./features/placeholder/placeholder').then((m) => m.Placeholder),
});

export const routes: Routes = [
  {
    path: 'login',
    title: 'Вход',
    canMatch: [guestGuard],
    loadComponent: () => import('./features/login/login').then((m) => m.Login),
  },
  {
    path: '',
    canMatch: [authGuard],
    loadComponent: () => import('./features/shell/shell').then((m) => m.Shell),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
      {
        path: 'dashboard',
        title: 'Главная склада',
        loadComponent: () => import('./features/dashboard/dashboard').then((m) => m.Dashboard),
      },
      page('stock', 'Остатки склада'),
      page('receipts', 'Приход товара'),
      page('receipts/new', 'Оформить приход'),
      page('products/new', 'Добавить товар'),
      page('reservation-requests', 'Запросы на резерв'),
      page('reservations', 'Резервы'),
      page('transfers', 'Перемещения'),
      page('purchase-requests', 'Запросы на закуп'),
      page('write-offs', 'Списание и корректировка'),
      page('movements', 'Журнал движений'),
    ],
  },
  { path: '**', redirectTo: '' },
];
