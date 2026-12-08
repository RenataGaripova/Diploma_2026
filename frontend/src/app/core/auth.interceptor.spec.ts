import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';
import { CurrentUser } from './models';

const USER: CurrentUser = {
  id: 1, phone: '+77011234567', first_name: 'Айдар', last_name: 'Нурланов', job_title: '',
  role: 'warehouse_manager', company: 1, company_name: 'ТОО «Тест»', warehouse: 1,
  warehouse_detail: { id: 1, name: 'Центральный', city: 'Алматы' }, has_multiple_warehouses: true,
};

describe('authInterceptor', () => {
  let http: HttpClient;
  let backend: HttpTestingController;
  let auth: AuthService;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([{ path: 'login', children: [] }]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
    auth = TestBed.inject(AuthService);
    auth.acceptSession({ access: 'old-token', user: USER });
  });

  afterEach(() => backend.verify());

  it('sends the token and asks for Russian messages', async () => {
    const done = firstValueFrom(http.get('/api/v1/dashboard/'));
    const req = backend.expectOne('/api/v1/dashboard/');
    expect(req.request.headers.get('Authorization')).toBe('Bearer old-token');
    expect(req.request.headers.get('Accept-Language')).toBe('ru');
    req.flush({});
    await done;
  });

  it('three parallel 401 answers lead to exactly one refresh', async () => {
    const urls = ['/api/v1/a/', '/api/v1/b/', '/api/v1/c/'];
    const results = urls.map((u) => firstValueFrom(http.get(u)));
    for (const u of urls) backend.expectOne(u).flush({}, { status: 401, statusText: 'Unauthorized' });

    await Promise.resolve();
    const refresh = backend.match('/api/v1/auth/refresh/');
    expect(refresh.length).toBe(1);
    refresh[0].flush({ access: 'new-token' });
    await new Promise((r) => setTimeout(r));

    for (const u of urls) {
      const retry = backend.expectOne(u);
      expect(retry.request.headers.get('Authorization')).toBe('Bearer new-token');
      retry.flush({ ok: u });
    }
    expect(await Promise.all(results)).toEqual(urls.map((u) => ({ ok: u })));
  });

  it('a failed refresh logs the user out', async () => {
    const result = firstValueFrom(http.get('/api/v1/a/')).catch((e) => e.status);
    backend.expectOne('/api/v1/a/').flush({}, { status: 401, statusText: 'Unauthorized' });
    await Promise.resolve();
    backend.expectOne('/api/v1/auth/refresh/').flush({}, { status: 401, statusText: 'Unauthorized' });
    expect(await result).toBe(401);
    expect(auth.isLoggedIn()).toBe(false);
  });

  it('marks a company with one warehouse as simplified', () => {
    expect(auth.singleWarehouse()).toBe(false);
    auth.acceptSession({ access: 't', user: { ...USER, has_multiple_warehouses: false } });
    expect(auth.singleWarehouse()).toBe(true);
  });
});
