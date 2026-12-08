import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { Warehouse } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { Dialog } from '../../shared/dialog';

/** Склады и города компании. Город — свободный текст, фиксированного списка нет. */
@Component({
  selector: 'app-warehouses',
  imports: [Dialog],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Склады и города</h1>
          <p class="page__sub">Если склад один, в интерфейсе нет выбора города, межгородских резервов и доставки</p>
        </div>
        <div class="page__actions"><button type="button" class="btn btn--primary" (click)="edit(null)">Добавить склад</button></div>
      </div>
      <section class="panel">
        <div class="table-wrap">
          <table class="table table--stack">
            <thead><tr><th>Город</th><th>Название</th><th>Адрес</th><th class="num">Сотрудников</th><th>Статус</th><th class="actions"></th></tr></thead>
            <tbody>
              @for (w of items(); track w.id) {
                <tr>
                  <td data-label="Город">{{ w.city }}</td><td data-label="Название">{{ w.name }}</td><td class="wide" data-label="Адрес">{{ w.address || '—' }}</td>
                  <td class="num" data-label="Сотрудников">{{ w.employees_count }}</td>
                  <td data-label="Статус"><span class="chip chip--{{ w.is_active ? 'green' : 'grey' }}">{{ w.is_active ? 'Работает' : 'Отключён' }}</span></td>
                  <td class="actions">
                    <button type="button" class="btn btn--outline btn--sm" (click)="edit(w)">Изменить</button>
                    <button type="button" class="btn btn--outline btn--sm" (click)="toggle(w)">{{ w.is_active ? 'Отключить' : 'Включить' }}</button>
                  </td>
                </tr>
              } @empty {
                <tr><td colspan="6" class="table__empty">{{ loading() ? 'Загружаем…' : 'Складов пока нет. Добавьте первый' }}</td></tr>
              }
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <app-dialog [title]="editing()?.id ? 'Изменить склад' : 'Новый склад'" [open]="editing() !== null" (closed)="editing.set(null)">
      <form class="form" (submit)="save($event)" novalidate>
        <label class="label">Город
          <input class="input" maxlength="64" [value]="form.city" (input)="form.city = $any($event.target).value"
                 [attr.aria-invalid]="!!errors()['city'] || null" />
          @if (errors()['city']; as m) { <span class="field-error">{{ m }}</span> }
        </label>
        <label class="label">Название
          <input class="input" maxlength="128" [value]="form.name" (input)="form.name = $any($event.target).value"
                 [attr.aria-invalid]="!!errors()['name'] || null" />
          @if (errors()['name']; as m) { <span class="field-error">{{ m }}</span> }
        </label>
        <label class="label">Адрес <span class="hint">необязательно</span>
          <input class="input" maxlength="255" [value]="form.address" (input)="form.address = $any($event.target).value" />
        </label>
        @if (errors()['non']; as m) { <p class="field-error" role="alert">{{ m }}</p> }
        <div class="form-actions">
          <button type="submit" class="btn btn--primary" [disabled]="saving()">Сохранить</button>
          <button type="button" class="btn btn--outline" (click)="editing.set(null)">Отмена</button>
        </div>
      </form>
    </app-dialog>
  `,
})
export class Warehouses {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  protected readonly items = signal<Warehouse[]>([]);
  protected readonly loading = signal(true);
  protected readonly editing = signal<Partial<Warehouse> | null>(null);
  protected readonly errors = signal<Record<string, string>>({});
  protected readonly saving = signal(false);
  protected form = { city: '', name: '', address: '' };

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      this.items.set(await this.api.get<Warehouse[]>('/warehouses/', { all: true }));
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось загрузить склады');
    } finally {
      this.loading.set(false);
    }
  }

  protected edit(w: Warehouse | null): void {
    this.form = { city: w?.city ?? '', name: w?.name ?? '', address: w?.address ?? '' };
    this.errors.set({});
    this.editing.set(w ?? {});
  }

  protected async save(event: Event): Promise<void> {
    event.preventDefault();
    const errors: Record<string, string> = {};
    if (!this.form.city.trim()) errors['city'] = 'Введите город';
    if (!this.form.name.trim()) errors['name'] = 'Введите название';
    this.errors.set(errors);
    if (Object.keys(errors).length) return;
    this.saving.set(true);
    const id = this.editing()?.id;
    try {
      if (id) await this.api.patch(`/warehouses/${id}/`, this.form);
      else await this.api.post('/warehouses/', this.form);
      this.editing.set(null);
      this.toast.success(id ? 'Склад сохранён' : 'Склад добавлен');
      await this.load();
      await this.auth.reloadUser();
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      const fields = { ...(err?.fields ?? {}) };
      if (!Object.keys(fields).length) {
        fields['non'] = err?.message.includes('already exists')
          ? 'Склад с таким названием уже есть'
          : (err?.message ?? 'Не удалось сохранить склад');
      }
      this.errors.set(fields);
    } finally {
      this.saving.set(false);
    }
  }

  protected async toggle(w: Warehouse): Promise<void> {
    try {
      await this.api.patch(`/warehouses/${w.id}/`, { is_active: !w.is_active });
      this.toast.success(w.is_active ? 'Склад отключён' : 'Склад включён');
      await this.load();
      await this.auth.reloadUser();
    } catch (e) {
      this.toast.error(e instanceof ApiError ? e.message : 'Не удалось изменить склад');
    }
  }
}
