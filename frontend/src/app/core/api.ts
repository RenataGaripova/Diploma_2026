import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';

export const API = '/api/v1';

type Params = Record<string, string | number | boolean | null | undefined | (string | number)[]>;

/** Ошибка API: текст для человека и ошибки по полям формы. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: Record<string, string> = {},
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function firstText(value: unknown): string | null {
  if (typeof value === 'string') return value;
  if (Array.isArray(value) && value.length) return firstText(value[0]);
  return null;
}

/** Переводит ответ сервера в понятное сообщение. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  if (!(error instanceof HttpErrorResponse)) {
    return new ApiError('Что-то пошло не так. Попробуйте ещё раз', 0);
  }
  if (error.status === 0) {
    return new ApiError('Нет связи с сервером. Проверьте интернет и попробуйте ещё раз', 0);
  }
  const body = error.error;
  const fields: Record<string, string> = {};
  let message: string | null = null;
  if (body && typeof body === 'object') {
    for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
      const text = firstText(value);
      if (!text) continue;
      if (key === 'detail' || key === 'non_field_errors') message ??= text;
      else fields[key] = text;
    }
  }
  if (!message) {
    const first = Object.values(fields)[0];
    message =
      first ??
      (error.status === 403
        ? 'Недостаточно прав для этого действия'
        : error.status === 404
          ? 'Не найдено. Возможно, данные уже изменились — обновите страницу'
          : error.status === 429
            ? 'Слишком много попыток. Подождите минуту'
            : error.status >= 500
              ? 'Ошибка на сервере. Попробуйте позже'
              : 'Проверьте введённые данные');
  }
  return new ApiError(message, error.status, fields);
}

/** У запросов с responseType 'blob' тело ошибки тоже Blob — читаем его как JSON. */
export async function blobErrorToJson(error: unknown): Promise<unknown> {
  if (!(error instanceof HttpErrorResponse) || !(error.error instanceof Blob)) return error;
  let body: unknown = null;
  try {
    body = JSON.parse(await error.error.text());
  } catch {
    body = null;
  }
  return new HttpErrorResponse({
    error: body,
    headers: error.headers,
    status: error.status,
    statusText: error.statusText,
    url: error.url ?? undefined,
  });
}

function toParams(params?: Params): HttpParams {
  let result = new HttpParams();
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value === null || value === undefined || value === '') continue;
    if (Array.isArray(value)) value.forEach((v) => (result = result.append(key, String(v))));
    else result = result.set(key, String(value));
  }
  return result;
}

/** Обёртка над HttpClient: промисы и единый формат ошибок. */
@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);

  async get<T>(path: string, params?: Params): Promise<T> {
    return this.run(this.http.get<T>(API + path, { params: toParams(params) }));
  }

  async post<T>(path: string, body: unknown = {}): Promise<T> {
    return this.run(this.http.post<T>(API + path, body));
  }

  async patch<T>(path: string, body: unknown): Promise<T> {
    return this.run(this.http.patch<T>(API + path, body));
  }

  /** Скачивает файл (с токеном) и отдаёт его браузеру под именем от сервера. */
  async download(path: string, fallbackName: string): Promise<void> {
    let response;
    try {
      response = await firstValueFrom(this.http.get(API + path, { responseType: 'blob', observe: 'response' }));
    } catch (error) {
      throw toApiError(await blobErrorToJson(error));
    }
    const header = response.headers.get('Content-Disposition') ?? '';
    const name = /filename="([^"]+)"/.exec(header)?.[1] ?? fallbackName;
    const url = URL.createObjectURL(response.body!);
    const link = document.createElement('a');
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  private async run<T>(request: import('rxjs').Observable<T>): Promise<T> {
    try {
      return await firstValueFrom(request);
    } catch (error) {
      throw toApiError(error);
    }
  }
}
