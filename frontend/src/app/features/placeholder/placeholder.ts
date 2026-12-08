import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';

/** Разделы, для которых ещё нет макета */
@Component({
  selector: 'app-placeholder',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="ph">
      <h1>{{ title }}</h1>
      <p>Макета этого раздела пока нет. Вернитесь на главную склада, там доступны основные действия.</p>
      <a class="btn btn--outline" routerLink="/dashboard">На главную</a>
    </div>
  `,
  styles: `
    .ph { padding: 22px 24px; display: grid; gap: 10px; justify-items: start; max-width: 60ch; }
    h1 { margin: 0; font-size: 20px; }
    p { margin: 0; color: var(--c-muted); }
  `,
})
export class Placeholder {
  protected readonly title = inject(ActivatedRoute).snapshot.title ?? 'Раздел';
}
