import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  effect,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../../core/api';
import { qty } from '../../core/labels';
import {
  AssistantAnswer,
  AttentionItem,
  FoundProduct,
  LowStockItem,
  StockSummary,
} from '../../core/models';
import { Icon } from '../../shared/icon';

interface Message {
  from: 'me' | 'bot';
  text: string;
  answer?: AssistantAnswer;
}

const REASONS: Record<AttentionItem['reason'], string> = {
  awaiting_answer: 'Ждёт ответа: товар ещё нужен?',
  to_receive: 'Едет к вам — подтвердите получение',
  to_ship: 'Ждёт отправки с вашего склада',
  stale_pending: 'Запрос ждёт решения больше суток',
  delivered: 'Доставлен в ваш город',
  old_reserve: 'В резерве больше 14 дней',
};

const QUICK = [
  { text: 'Что заканчивается?', label: 'Низкие остатки' },
  { text: 'Какие резервы требуют внимания?', label: 'Резервы: внимание' },
  { text: 'Анализ остатков', label: 'Анализ остатков' },
];

/**
 * Помощник: анализ остатков, предупреждения о низких остатках и резервы,
 * требующие внимания. Цифры всегда из ответа сервера (data), а не из текста ИИ.
 */
@Component({
  selector: 'app-assistant',
  imports: [Icon, DatePipe, RouterLink],
  templateUrl: './assistant.html',
  styleUrl: './assistant.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Assistant {
  private readonly api = inject(Api);
  readonly open = input(false);
  readonly closed = output<void>();

  protected readonly messages = signal<Message[]>([
    {
      from: 'bot',
      text: 'Здравствуйте! Покажу, что заканчивается, какие резервы требуют внимания, '
        + 'сделаю обзор остатков или найду товар. Нажмите кнопку или спросите своими словами.',
    },
  ]);
  protected readonly busy = signal(false);
  protected readonly draft = signal('');
  protected readonly quick = QUICK;
  protected readonly reasons = REASONS;
  protected readonly qty = qty;
  private readonly log = viewChild<ElementRef<HTMLElement>>('log');
  private readonly field = viewChild<ElementRef<HTMLInputElement>>('field');

  constructor() {
    effect(() => {
      if (this.open()) setTimeout(() => this.field()?.nativeElement.focus(), 50);
    });
  }

  protected low(a: AssistantAnswer) {
    return a.intent === 'low_stock' ? (a.data as LowStockItem[] | null) ?? [] : [];
  }
  protected attention(a: AssistantAnswer) {
    return a.intent === 'attention' ? (a.data as AttentionItem[] | null) ?? [] : [];
  }
  protected summary(a: AssistantAnswer) {
    return a.intent === 'stock_summary' ? (a.data as StockSummary | null) : null;
  }
  protected found(a: AssistantAnswer) {
    return a.intent === 'find_product' ? (a.data as FoundProduct[] | null) ?? [] : [];
  }

  protected async ask(text: string): Promise<void> {
    const message = text.trim();
    if (!message || this.busy()) return;
    this.messages.update((m) => [...m, { from: 'me', text: message }]);
    this.draft.set('');
    this.busy.set(true);
    this.scroll();
    try {
      const answer = await this.api.post<AssistantAnswer>('/assistant/chat/', { message });
      this.messages.update((m) => [...m, { from: 'bot', text: answer.reply, answer }]);
    } catch (e) {
      const text = e instanceof Error ? e.message : 'Не получилось ответить. Попробуйте ещё раз';
      this.messages.update((m) => [...m, { from: 'bot', text }]);
    } finally {
      this.busy.set(false);
      this.scroll();
    }
  }

  protected submit(event: Event): void {
    event.preventDefault();
    void this.ask(this.draft());
  }

  protected onInput(event: Event): void {
    this.draft.set((event.target as HTMLInputElement).value);
  }

  private scroll(): void {
    setTimeout(() => {
      const el = this.log()?.nativeElement;
      if (el) el.scrollTop = el.scrollHeight;
    });
  }
}
