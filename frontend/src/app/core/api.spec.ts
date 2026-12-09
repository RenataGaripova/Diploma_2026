import { HttpErrorResponse } from '@angular/common/http';
import { blobErrorToJson, toApiError } from './api';
import { homeFor } from './auth.guard';
import { qty, unit } from './labels';

describe('toApiError', () => {
  it('uses detail from the server', () => {
    const e = toApiError(new HttpErrorResponse({ status: 400, error: { detail: 'Не хватает остатка' } }));
    expect(e.message).toBe('Не хватает остатка');
    expect(e.status).toBe(400);
  });

  it('keeps field errors for the form', () => {
    const e = toApiError(new HttpErrorResponse({ status: 400, error: { quantity: ['Неверное число'] } }));
    expect(e.fields['quantity']).toBe('Неверное число');
  });

  it('explains a lost connection', () => {
    expect(toApiError(new HttpErrorResponse({ status: 0 })).message).toContain('Нет связи');
  });

  it('explains forbidden actions', () => {
    expect(toApiError(new HttpErrorResponse({ status: 403, error: {} })).message).toContain('прав');
  });
});

describe('blobErrorToJson', () => {
  it('reads the server message from a file download error', async () => {
    const blob = new Blob([JSON.stringify({ detail: 'У вас недостаточно прав' })], { type: 'application/json' });
    const e = toApiError(await blobErrorToJson(new HttpErrorResponse({ status: 403, error: blob })));
    expect(e.message).toBe('У вас недостаточно прав');
    expect(e.status).toBe(403);
  });

  it('falls back to a plain message when the body is not JSON', async () => {
    const e = toApiError(await blobErrorToJson(new HttpErrorResponse({ status: 500, error: new Blob(['oops']) })));
    expect(e.message).toContain('сервере');
  });
});

describe('formatting', () => {
  it('shows quantities without trailing zeros, Russian style', () => {
    expect(qty('1200.500')).toBe('1 200,5'.replace(' ', ' '));
    expect(qty('120.000')).toBe('120');
    expect(qty(null)).toBe('—');
  });

  it('translates units', () => {
    expect(unit('pcs')).toBe('шт');
    expect(unit('kg')).toBe('кг');
  });

  it('sends every role to its own start page', () => {
    expect(homeFor('seller')).toBe('/catalog');
    expect(homeFor('warehouse_manager')).toBe('/dashboard');
    expect(homeFor('admin')).toBe('/overview');
    expect(homeFor('platform_admin')).toBe('/companies');
  });
});
