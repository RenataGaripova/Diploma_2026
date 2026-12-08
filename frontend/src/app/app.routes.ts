import { Routes } from '@angular/router';
import { authGuard, guestGuard, homeRedirect, roleGuard } from './core/auth.guard';
import { UserRole } from './core/models';

const PA: UserRole = 'platform_admin';
const AD: UserRole = 'admin';
const MG: UserRole = 'warehouse_manager';
const SE: UserRole = 'seller';

const only = (...roles: UserRole[]) => ({ canMatch: [roleGuard], data: { roles } });

export const routes: Routes = [
  {
    path: 'login',
    title: 'Вход',
    canMatch: [guestGuard],
    loadComponent: () => import('./features/login/login').then((m) => m.Login),
  },
  {
    path: 'invite/:token',
    title: 'Приглашение',
    loadComponent: () => import('./features/invite/invite').then((m) => m.Invite),
  },
  {
    path: '',
    canMatch: [authGuard],
    loadComponent: () => import('./features/shell/shell').then((m) => m.Shell),
    children: [
      { path: '', pathMatch: 'full', canMatch: [homeRedirect], children: [] },
      {
        path: 'dashboard',
        title: 'Главная склада',
        ...only(MG),
        loadComponent: () => import('./features/dashboard/dashboard').then((m) => m.Dashboard),
      },
      {
        path: 'overview',
        title: 'Обзор компании',
        ...only(AD),
        loadComponent: () => import('./features/overview/overview').then((m) => m.Overview),
      },
      {
        path: 'catalog',
        title: 'Наличие товаров',
        ...only(SE),
        loadComponent: () => import('./features/stock/stock').then((m) => m.StockPage),
      },
      {
        path: 'stock',
        title: 'Остатки',
        ...only(AD, MG),
        loadComponent: () => import('./features/stock/stock').then((m) => m.StockPage),
      },
      {
        path: 'receipts',
        title: 'Приход товара',
        ...only(MG),
        loadComponent: () => import('./features/receipts/receipts').then((m) => m.Receipts),
      },
      { path: 'receipts/new', redirectTo: 'receipts' },
      {
        path: 'products/new',
        title: 'Новый товар',
        ...only(AD, MG),
        loadComponent: () => import('./features/receipts/product-form').then((m) => m.ProductForm),
      },
      {
        path: 'reservation-requests',
        title: 'Запросы на резерв',
        ...only(MG),
        data: { roles: [MG], box: 'review' },
        loadComponent: () => import('./features/reservations/reservations').then((m) => m.ReservationsPage),
      },
      {
        path: 'reservations',
        title: 'Резервы',
        ...only(AD, MG, SE),
        loadComponent: () => import('./features/reservations/reservations').then((m) => m.ReservationsPage),
      },
      {
        path: 'transfers',
        title: 'Перемещения',
        canMatch: [roleGuard],
        data: { roles: [AD, MG, SE], box: 'transfers' },
        loadComponent: () => import('./features/reservations/reservations').then((m) => m.ReservationsPage),
      },
      {
        path: 'purchase-requests',
        title: 'Запросы на закуп',
        ...only(AD, MG, SE),
        loadComponent: () => import('./features/purchases/purchases').then((m) => m.PurchasesPage),
      },
      {
        path: 'write-offs',
        title: 'Списание и корректировка',
        ...only(MG),
        loadComponent: () => import('./features/write-offs/write-offs').then((m) => m.WriteOffs),
      },
      {
        path: 'movements',
        title: 'Журнал движений',
        ...only(AD, MG),
        loadComponent: () => import('./features/movements/movements').then((m) => m.Movements),
      },
      {
        path: 'employees',
        title: 'Сотрудники',
        ...only(AD),
        loadComponent: () => import('./features/employees/employees').then((m) => m.Employees),
      },
      {
        path: 'warehouses',
        title: 'Склады и города',
        ...only(AD),
        loadComponent: () => import('./features/warehouses/warehouses').then((m) => m.Warehouses),
      },
      {
        path: 'history',
        title: 'История действий',
        ...only(AD),
        loadComponent: () => import('./features/history/history').then((m) => m.HistoryPage),
      },
      {
        path: 'companies',
        title: 'Компании',
        ...only(PA),
        loadComponent: () => import('./features/companies/companies').then((m) => m.Companies),
      },
      {
        path: 'notifications',
        title: 'Уведомления',
        ...only(AD, MG, SE),
        loadComponent: () => import('./features/notifications/notifications').then((m) => m.NotificationsPage),
      },
    ],
  },
  { path: '**', redirectTo: '' },
];
