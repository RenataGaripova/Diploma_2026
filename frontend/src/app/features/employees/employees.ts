import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { ROLE_LABELS, phone } from '../../core/labels';
import { Employee, Invitation, UserRole, WarehouseBrief } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { Dialog } from '../../shared/dialog';
import { Icon } from '../../shared/icon';

type CompanyRole = Exclude<UserRole, 'platform_admin'>;
const COMPANY_ROLES: CompanyRole[] = ['admin', 'warehouse_manager', 'seller'];

/**
 * Сотрудники компании. Новых добавляют только по ссылке-приглашению:
 * ссылку показываем один раз, админ сам пересылает её, например в WhatsApp.
 */
@Component({
  selector: 'app-employees',
  imports: [Dialog, DatePipe, Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './employees.html',
})
export class Employees {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);

  protected readonly me = computed(() => this.auth.currentUser()?.id);
  protected readonly single = this.auth.singleWarehouse;
  protected readonly employees = signal<Employee[]>([]);
  protected readonly invitations = signal<Invitation[]>([]);
  protected readonly warehouses = signal<WarehouseBrief[]>([]);
  protected readonly loading = signal(true);
  protected readonly roleFilter = signal('');
  protected readonly roles = ROLE_LABELS;
  protected readonly companyRoles = COMPANY_ROLES;
  protected readonly phone = phone;

  // приглашение
  protected readonly inviting = signal(false);
  protected inviteForm = { phone: '', role: 'seller' as CompanyRole, warehouse: '' };
  protected readonly inviteErrors = signal<Record<string, string>>({});
  protected readonly link = signal<string | null>(null);
  protected readonly saving = signal(false);

  // изменение сотрудника
  protected readonly editing = signal<Employee | null>(null);
  protected editForm = { role: 'seller' as CompanyRole, warehouse: '', job_title: '' };
  protected readonly editErrors = signal<Record<string, string>>({});

  // временный пароль
  protected readonly resetting = signal<Employee | null>(null);
  protected readonly newPassword = signal('');
  protected readonly passwordError = signal<string | null>(null);

  protected readonly shown = computed(() =>
    this.employees().filter((e) => !this.roleFilter() || e.role === this.roleFilter()),
  );
  protected readonly pending = computed(() => this.invitations().filter((i) => i.status === 'pending'));

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      const [employees, invitations, warehouses] = await Promise.all([
        this.api.get<Employee[]>('/employees/'),
        this.api.get<Invitation[]>('/invitations/'),
        this.api.get<WarehouseBrief[]>('/warehouses/'),
      ]);
      this.employees.set(employees);
      this.invitations.set(invitations);
      this.warehouses.set(warehouses);
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось загрузить сотрудников');
    } finally {
      this.loading.set(false);
    }
  }

  protected warehouseName(id: number | null): string {
    const w = this.warehouses().find((x) => x.id === id);
    return w ? `${w.city} · ${w.name}` : '—';
  }

  protected needsWarehouse(role: string): boolean {
    return role !== 'admin';
  }

  // ---- приглашение ----
  protected openInvite(): void {
    const only = this.warehouses().length === 1 ? String(this.warehouses()[0].id) : '';
    this.inviteForm = { phone: '', role: 'seller', warehouse: only };
    this.inviteErrors.set({});
    this.link.set(null);
    this.inviting.set(true);
  }

  protected async invite(event: Event): Promise<void> {
    event.preventDefault();
    const errors: Record<string, string> = {};
    if (this.inviteForm.phone.replace(/\D/g, '').length < 10) errors['phone'] = 'Введите номер, например +7 701 123 45 67';
    if (this.needsWarehouse(this.inviteForm.role) && !this.inviteForm.warehouse) errors['warehouse'] = 'Выберите склад';
    this.inviteErrors.set(errors);
    if (Object.keys(errors).length) return;
    this.saving.set(true);
    try {
      const inv = await this.api.post<Invitation>('/invitations/', {
        phone: this.inviteForm.phone,
        role: this.inviteForm.role,
        warehouse: this.needsWarehouse(this.inviteForm.role) ? Number(this.inviteForm.warehouse) : null,
      });
      this.link.set(inv.invite_url ?? null);
      void this.load();
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      this.inviteErrors.set(err && Object.keys(err.fields).length ? err.fields : { phone: err?.message ?? 'Не удалось' });
    } finally {
      this.saving.set(false);
    }
  }

  protected async resend(inv: Invitation): Promise<void> {
    try {
      const fresh = await this.api.post<Invitation>(`/invitations/${inv.id}/resend/`);
      this.inviteForm = { phone: inv.phone, role: inv.role as CompanyRole, warehouse: String(inv.warehouse ?? '') };
      this.link.set(fresh.invite_url ?? null);
      this.inviting.set(true);
      this.toast.success('Новая ссылка создана, старая больше не работает');
      void this.load();
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось');
    }
  }

  protected async cancelInvite(inv: Invitation): Promise<void> {
    try {
      await this.api.post(`/invitations/${inv.id}/cancel/`);
      this.toast.success('Приглашение отменено');
      void this.load();
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось');
    }
  }

  protected async copy(text: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(text);
      this.toast.success('Ссылка скопирована. Отправьте её сотруднику, например в WhatsApp');
    } catch {
      this.toast.error('Скопируйте ссылку вручную');
    }
  }

  protected whatsapp(url: string): string {
    const text = `Приглашение в систему складского учёта «${this.auth.currentUser()?.company_name ?? ''}»: ${url}`;
    return `https://wa.me/?text=${encodeURIComponent(text)}`;
  }

  // ---- изменение ----
  protected openEdit(e: Employee): void {
    this.editForm = {
      role: e.role as CompanyRole,
      warehouse: e.warehouse ? String(e.warehouse.id) : '',
      job_title: e.job_title,
    };
    this.editErrors.set({});
    this.editing.set(e);
  }

  protected async saveEdit(event: Event): Promise<void> {
    event.preventDefault();
    const e = this.editing();
    if (!e) return;
    if (this.needsWarehouse(this.editForm.role) && !this.editForm.warehouse) {
      this.editErrors.set({ warehouse: 'Для этой роли нужен склад' });
      return;
    }
    const body: Record<string, unknown> = { job_title: this.editForm.job_title.trim() };
    if (e.id !== this.me()) {
      body['role'] = this.editForm.role;
      body['warehouse'] = this.editForm.warehouse ? Number(this.editForm.warehouse) : null;
    }
    try {
      await this.api.patch(`/employees/${e.id}/`, body);
      this.editing.set(null);
      this.toast.success('Сотрудник сохранён');
      void this.load();
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : null;
      this.editErrors.set(apiErr && Object.keys(apiErr.fields).length ? apiErr.fields : { role: apiErr?.message ?? 'Не удалось' });
    }
  }

  protected async toggleActive(e: Employee): Promise<void> {
    try {
      await this.api.post(`/employees/${e.id}/${e.is_active ? 'deactivate' : 'activate'}/`);
      this.toast.success(e.is_active ? `${e.full_name} больше не может войти` : `${e.full_name} снова может войти`);
      void this.load();
    } catch (err) {
      this.toast.error(err instanceof ApiError ? err.message : 'Не удалось');
    }
  }

  // ---- пароль ----
  protected openReset(e: Employee): void {
    this.newPassword.set('');
    this.passwordError.set(null);
    this.resetting.set(e);
  }

  protected async savePassword(event: Event): Promise<void> {
    event.preventDefault();
    const e = this.resetting();
    if (!e) return;
    try {
      await this.api.post(`/employees/${e.id}/set-password/`, { password: this.newPassword() });
      this.resetting.set(null);
      this.toast.success('Временный пароль задан. Сообщите его сотруднику лично');
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : null;
      this.passwordError.set(apiErr?.fields['password'] ?? apiErr?.message ?? 'Не удалось');
    }
  }
}
