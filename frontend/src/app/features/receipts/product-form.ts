import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Api, ApiError } from '../../core/api';
import { AuthService } from '../../core/auth.service';
import { UNITS } from '../../core/labels';
import { Product } from '../../core/models';
import { ToastService } from '../../core/toast.service';

/** Новый товар в справочнике компании (артикул уникален внутри компании). */
@Component({
  selector: 'app-product-form',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <div class="page__head">
        <div>
          <h1 class="page__title">Новый товар</h1>
          <p class="page__sub">Товар появится в справочнике компании без остатка. Остаток вносится приходом.</p>
        </div>
      </div>
      <section class="panel">
        <form class="form pf" (submit)="submit($event)" novalidate>
          <label class="label">Наименование
            <input class="input" maxlength="255" [value]="name()" (input)="name.set($any($event.target).value)"
                   [attr.aria-invalid]="!!errors()['name'] || null" />
            @if (errors()['name']; as m) { <span class="field-error">{{ m }}</span> }
          </label>
          <div class="form-row">
            <label class="label">Артикул
              <input class="input" maxlength="64" [value]="sku()" (input)="sku.set($any($event.target).value)"
                     [attr.aria-invalid]="!!errors()['sku'] || null" />
              @if (errors()['sku']; as m) { <span class="field-error">{{ m }}</span> }
            </label>
            <label class="label">Единица измерения
              <select class="select" (change)="unitCode.set($any($event.target).value)">
                @for (u of units; track u[0]) {
                  <option [value]="u[0]" [selected]="unitCode() === u[0]">{{ u[1] }}</option>
                }
              </select>
            </label>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn--primary" [disabled]="saving()" [attr.aria-busy]="saving()">Сохранить</button>
            <a class="btn btn--outline" [routerLink]="back()">Отмена</a>
          </div>
        </form>
      </section>
    </div>
  `,
  styles: `.pf { padding: 14px; }`,
})
export class ProductForm {
  private readonly api = inject(Api);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly router = inject(Router);

  protected readonly name = signal('');
  protected readonly sku = signal('');
  protected readonly unitCode = signal('pcs');
  protected readonly errors = signal<Record<string, string>>({});
  protected readonly saving = signal(false);
  protected readonly units = Object.entries(UNITS);
  protected readonly back = computed(() => (this.auth.role() === 'warehouse_manager' ? '/receipts' : '/stock'));

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    const errors: Record<string, string> = {};
    if (!this.name().trim()) errors['name'] = 'Введите наименование';
    if (!this.sku().trim()) errors['sku'] = 'Введите артикул';
    this.errors.set(errors);
    if (Object.keys(errors).length) return;
    this.saving.set(true);
    try {
      const product = await this.api.post<Product>('/products/', {
        name: this.name().trim(),
        sku: this.sku().trim(),
        unit: this.unitCode(),
      });
      this.toast.success(`Товар добавлен: ${product.name}`);
      await this.router.navigateByUrl(this.back());
    } catch (e) {
      const err = e instanceof ApiError ? e : null;
      const fields = { ...(err?.fields ?? {}) };
      if (fields['sku']?.includes('SKU')) fields['sku'] = 'Товар с таким артикулом уже есть в компании';
      this.errors.set(fields);
      if (!Object.keys(fields).length) this.toast.error(err?.message ?? 'Товар не сохранён');
    } finally {
      this.saving.set(false);
    }
  }
}
