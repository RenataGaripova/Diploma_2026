import { ChangeDetectionStrategy, Component, inject, input, output, signal } from '@angular/core';
import { Api } from '../core/api';
import { unit } from '../core/labels';
import { Page, Product } from '../core/models';

/** Поиск товара по названию или артикулу (запрос к серверу с задержкой). */
@Component({
  selector: 'app-product-picker',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="pp">
      <input class="input" type="search" [id]="inputId()" autocomplete="off"
             placeholder="Название или артикул" role="combobox"
             [attr.aria-expanded]="open()" [attr.aria-controls]="inputId() + '-list'"
             [attr.aria-invalid]="invalid() || null"
             [value]="selected()?.name ?? query()" (input)="onInput($event)" (focus)="open.set(results().length > 0)" />
      @if (open()) {
        <ul class="pp__list" role="listbox" [id]="inputId() + '-list'">
          @for (p of results(); track p.id) {
            <li role="option" [attr.aria-selected]="selected()?.id === p.id">
              <button type="button" (click)="choose(p)">
                <span class="pp__name">{{ p.name }}</span>
                <span class="pp__meta">{{ p.sku }} · {{ unitOf(p.unit) }}</span>
              </button>
            </li>
          } @empty {
            <li class="pp__empty">{{ loading() ? 'Ищем…' : 'Ничего не найдено' }}</li>
          }
        </ul>
      }
    </div>
  `,
  styles: `
    .pp { position: relative; }
    .pp__list { position: absolute; z-index: 20; left: 0; right: 0; top: calc(100% + 4px); margin: 0;
      padding: 4px; list-style: none; background: var(--c-surface); border: 1px solid var(--c-border-strong);
      border-radius: var(--radius); box-shadow: 0 10px 30px rgba(17,24,39,.12); max-height: 260px; overflow: auto; }
    .pp__list button { display: grid; width: 100%; padding: 7px 9px; border: 0; border-radius: 6px;
      background: none; text-align: left; cursor: pointer; }
    .pp__list button:hover, .pp__list button:focus-visible { background: var(--c-primary-soft); outline: none; }
    .pp__name { font-weight: 600; font-size: 12.5px; }
    .pp__meta { font-size: 11px; color: var(--c-muted); }
    .pp__empty { padding: 8px 9px; color: var(--c-muted); font-size: 12px; }
  `,
})
export class ProductPicker {
  private readonly api = inject(Api);
  readonly inputId = input('product');
  readonly invalid = input(false);
  readonly picked = output<Product | null>();

  protected readonly query = signal('');
  protected readonly results = signal<Product[]>([]);
  protected readonly selected = signal<Product | null>(null);
  protected readonly open = signal(false);
  protected readonly loading = signal(false);
  private timer: ReturnType<typeof setTimeout> | undefined;
  protected readonly unitOf = unit;

  protected onInput(event: Event): void {
    const value = (event.target as HTMLInputElement).value;
    this.query.set(value);
    if (this.selected()) {
      this.selected.set(null);
      this.picked.emit(null);
    }
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.search(value), 250);
  }

  private async search(value: string): Promise<void> {
    if (!value.trim()) {
      this.results.set([]);
      this.open.set(false);
      return;
    }
    this.loading.set(true);
    this.open.set(true);
    try {
      const page = await this.api.get<Page<Product>>('/products/', { search: value.trim(), page_size: 8 });
      this.results.set(page.results.filter((p) => p.is_active));
    } catch {
      this.results.set([]);
    } finally {
      this.loading.set(false);
    }
  }

  protected choose(p: Product): void {
    this.selected.set(p);
    this.open.set(false);
    this.picked.emit(p);
  }

  reset(): void {
    this.selected.set(null);
    this.query.set('');
    this.results.set([]);
  }
}
