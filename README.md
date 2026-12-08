# SmartStock

Система умного складского учёта для розничных компаний с одним или несколькими складами в разных городах.
Бэкенд на Django и Django REST Framework, авторизация через JWT, интерфейс на Angular (русский).
Сообщения API — на английском, русском и казахском (заголовок `Accept-Language`).

Роли: владелец сервиса, администратор компании, ответственный за склад, продавец.
Резервы на своём и чужом складе с доставкой между городами, напоминание «товар ещё нужен?»
через 7 дней, закупы, журнал движений, приглашения сотрудников по ссылке, помощник
(низкие остатки, резервы, требующие внимания, обзор остатков).

## Требования

- Python 3.12+
- GNU gettext (нужен для компиляции переводов; на macOS: `brew install gettext`)
- PostgreSQL 15+ (prod и тесты; для быстрого локального запуска можно SQLite)
- Node.js 22.22+ или 24.15+ (интерфейс)

## Запуск локально

```bash
# 1. Виртуальное окружение и зависимости
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2. Переменные окружения
cp settings/.env.example settings/.env
# заполните settings/.env (см. ниже)

# 3. База данных и переводы
python manage.py migrate
python manage.py compilemessages --ignore=venv

# 4. Администратор и запуск
python manage.py createsuperuser
python manage.py runserver
```

После запуска доступны:

- админка: `http://127.0.0.1:8000/<SMARTSTOCK_ADMIN_SITE_URL>`
- Swagger: http://127.0.0.1:8000/api/docs/swagger/
- ReDoc: http://127.0.0.1:8000/api/docs/redoc/

## Быстрый старт с PostgreSQL и демо-данными

```bash
bash scripts/dev-db.sh                # свой PostgreSQL проекта в .pgdata/, порт 54329
bash scripts/dev-server.sh            # API на http://localhost:8000 (миграции — сами)
cd frontend && npm install && npm start   # интерфейс на http://localhost:4200, /api проксируется
```

Демо-данные (вымышленная компания с тремя городами и все роли, плюс компания с одним складом):

```bash
SMARTSTOCK_DB_HOST=localhost SMARTSTOCK_DB_PORT=54329 SMARTSTOCK_DB_NAME=smartstock \
SMARTSTOCK_DB_USER=smartstock SMARTSTOCK_DB_PASSWORD= python manage.py seed_demo
```

Команда печатает телефоны для входа и один раз — случайный пароль (или задайте `--password`).
Телефоны вида +7 000 000 00 NN — вымышленные.

## Тесты

```bash
bash scripts/test-backend.sh                    # все тесты бэкенда на PostgreSQL
bash scripts/test-backend.sh --tag=isolation    # изоляция компаний (API и сама база)
bash scripts/test-backend.sh --tag=roles        # права каждой роли на каждом эндпоинте
bash scripts/test-backend.sh --tag=concurrency  # два одновременных подтверждения
bash scripts/test-backend.sh --tag=reminders    # напоминания о резерве
bash scripts/check-migrations.sh                # миграции в порядке
bash scripts/test-frontend.sh                   # тесты и сборка интерфейса
```

Блокировки строк и составные внешние ключи работают только в PostgreSQL, поэтому тесты идут на нём.

## Как устроено

- Остаток меняется только записью в журнал (`StockMovement`) и операциями с резервом.
  Все операции резервов в `apps/reservations/services.py`: одна транзакция, блокировка
  резерва, затем строки остатка (`select_for_update`).
- Изоляция компаний: компания берётся из аккаунта, а PostgreSQL сам не даёт связать данные
  разных компаний — составные внешние ключи `(x_id, company_id)` и триггер для ссылок на
  владельца сервиса (миграция `apps/history/migrations/0003_company_isolation.py`).
- Напоминания: `python manage.py send_reservation_reminders` или `POST /api/v1/jobs/reminders/`
  с заголовком `X-Job-Token`; без ответа повторяются раз в сутки. Ещё они отправляются, когда
  сотрудники открывают приложение.
- «Получен» у закупа не меняет остаток: ответственный оформляет приход.
- Помощник (`apps/assistant`) считает всё сам; с ключом Gemini ИИ только формулирует ответ.

## Публикация (бесплатно: Render + Neon)

Один Docker-образ: Angular собирается и раздаётся Django (WhiteNoise) с того же адреса, что и API
— это нужно для cookie обновления сессии (`SameSite=Strict`).

1. Neon (neon.com): создать проект, скопировать строку подключения `postgresql://...?sslmode=require`.
2. Render (render.com): New → Blueprint → этот репозиторий (`render.yaml`), заполнить
   `SMARTSTOCK_DATABASE_URL`, `SMARTSTOCK_ADMIN_SITE_URL`, `SMARTSTOCK_OWNER_PHONE`,
   `SMARTSTOCK_OWNER_PASSWORD`, `SMARTSTOCK_DEMO_PASSWORD`.
3. GitHub → Settings → Secrets → Actions: `SMARTSTOCK_URL` и `SMARTSTOCK_JOB_TOKEN`
   (значение из Render) — для ежечасного `.github/workflows/reminders.yml`.

Ограничения бесплатного плана: сервис засыпает после 15 минут без запросов и просыпается около
минуты; база Neon — 1 ГБ; данные демо — вымышленные.

## Переменные окружения

Файл `settings/.env`:

| Переменная | Описание |
|---|---|
| `SMARTSTOCK_ENV_ID` | `local` или `prod` — какой файл настроек из `settings/env/` использовать |
| `SMARTSTOCK_SECRET_KEY` | секретный ключ Django |
| `SMARTSTOCK_ADMIN_SITE_URL` | путь к админке, например `admin/` (со слэшем в конце) |
| `SMARTSTOCK_DB_*` | параметры PostgreSQL (только для `prod`) |
| `SMARTSTOCK_ALLOWED_HOSTS` | домены через запятую (только для `prod`) |
| `SMARTSTOCK_CSRF_TRUSTED_ORIGINS` | адреса с протоколом через запятую, например `https://example.com` (только для `prod`) |

| `SMARTSTOCK_DATABASE_URL` | строка подключения PostgreSQL вместо `SMARTSTOCK_DB_*` (prod) |
| `SMARTSTOCK_JOB_TOKEN` | секрет для `POST /api/v1/jobs/reminders/` (пусто — выключено) |
| `SMARTSTOCK_OWNER_PHONE`, `SMARTSTOCK_OWNER_PASSWORD` | владелец сервиса, создаётся при старте, если его нет |
| `SMARTSTOCK_DEMO_SEED`, `SMARTSTOCK_DEMO_PASSWORD` | `1` — создать демо-компании при старте |
| `SMARTSTOCK_GEMINI_API_KEY` | необязательный ключ ИИ для чата помощника (без него — ответы по правилам) |

Для `local` переменные `SMARTSTOCK_DB_*`, `SMARTSTOCK_ALLOWED_HOSTS` и `SMARTSTOCK_CSRF_TRUSTED_ORIGINS` можно оставить пустыми.

Сгенерировать секретный ключ:

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

## Переводы

Скомпилированные файлы `.mo` не хранятся в репозитории, поэтому после клонирования и при каждом деплое нужно выполнить `compilemessages`.

Чтобы добавить новые строки в перевод:

```bash
python manage.py makemessages -l ru -l kk --ignore=venv
# заполните msgstr в locale/<язык>/LC_MESSAGES/django.po
python manage.py compilemessages --ignore=venv
```

Язык ответа API выбирается по заголовку `Accept-Language` (`en`, `ru`, `kk`).

## Структура проекта

```
apps/
  abstracts/      общие абстрактные модели, проверка принадлежности компании
  companies/      компании и склады
  users/          кастомная модель пользователя (вход по телефону)
  products/       категории и товары
  inventory/      остатки по складам и журнал движений
  reservations/   запросы на резерв и межскладские перемещения
  purchases/      запросы на закуп
  notifications/  уведомления пользователей
  history/        единая история действий персонала
  assistant/      помощник: низкие остатки, резервы, обзор остатков
frontend/        интерфейс на Angular
scripts/         запуск, тесты, свой PostgreSQL
settings/
  conf.py      переменные окружения, DRF, JWT, OpenAPI
  base.py      общие настройки Django
  env/         local.py и prod.py
locale/        переводы на ru и kk
```

## Лицензия

MIT — см. [LICENSE](LICENSE).
