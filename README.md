# AutoResume — Telegram-бот + API для автоматизации поиска работы

![AutoResume](docs/cover.png)

Готовый продукт «под ключ»: Telegram-бот собирает профиль, генерирует резюме и
сопроводительное письмо под конкретную вакансию, ищет вакансии на hh.ru,
SuperJob и «Работе России», отправляет отклики, считает дневные лимиты по тарифу
и умеет работать в режиме автоотправки. Всё это — с REST API, веб-админкой,
платежами и 115 автотестами.

Что уже работает без единой внешней ключа: демо-площадка (`demo`) проходит весь
сценарий от профиля до отклика, а AI при отсутствии ключа переключается на
шаблонный генератор. То есть проект можно показать, запустить и продать как
работающий продукт, а не как набор заготовок.

## Что получает покупатель

| Блок | Что внутри |
|---|---|
| Бот | 13 команд, FSM-диалоги, меню площадок, ru/en, антифлуд, согласие 152-ФЗ |
| API | 27 эндпоинтов на FastAPI: авторизация Telegram, профиль, резюме, вакансии, отклики, лимиты, подписки, платежи, аналитика, вебхук оплаты |
| Админка | Вход по паролю + TOTP, дашборд, пользователи, платежи, журнал, правка лимитов и AI-промптов |
| Домен | AI-генерация с фолбэком, лимиты тарифов, площадки (hh.ru OAuth, SuperJob, «Работа России», demo), воркер автоотправки |
| Данные | SQLAlchemy 2.0: SQLite из коробки, PostgreSQL через `DATABASE_URL` |
| Эксплуатация | Dockerfile + docker-compose, `.env.example`, 115 автотестов |

## Скриншоты и превью

![Архитектура](docs/architecture.png)

Страницы админ-панели, отрендеренные из реального приложения (откройте в браузере):

- [Дашборд](docs/preview/admin-dashboard.html) · [Пользователи](docs/preview/admin-users.html) · [Платежи](docs/preview/admin-payments.html)
- [Журнал](docs/preview/admin-logs.html) · [Настройки](docs/preview/admin-settings.html) · [Вход](docs/preview/admin-login.html)

Интерактивная документация API — `/docs` после запуска (Swagger UI).

## Быстрый старт

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # BOT_TOKEN и секреты
npm start                       # API на http://127.0.0.1:3000
python -m app.bot.run           # бот (long polling)
```

`npm start` запускает `uvicorn app.main:app` на порту 3000; без npm —
`uvicorn app.main:app --host 0.0.0.0 --port 3000`. `BOT_RUN_WITH_API=true`
поднимает бота в одном процессе с API.

Полный стек в Docker (PostgreSQL + Redis + API + бот):

```bash
export POSTGRES_PASSWORD=... BOT_TOKEN=...
docker compose up --build
```

Без `BOT_TOKEN` бот не стартует, но API, админка и все тесты работают — удобно
для разработки и приёмки.

## Режимы без внешних ключей

- **AI**: без `AI_API_KEY` (или при ошибке провайдера) резюме и письма собирает
  шаблонный генератор из фактов профиля — бот остаётся рабочим.
- **Площадки**: hh.ru ищет по открытому API без ключей; `superjob` требует
  `SUPERJOB_API_KEY`; «Работа России» работает на открытых данных; `demo` даёт
  локальные вакансии и полноценные отклики.
- **Платежи**: без `TELEGRAM_PAYMENT_TOKEN`/ЮKassa платёж создаётся в статусе
  `pending`, доступ выдаётся вручную из админки.

## Подключение hh.ru (OAuth)

1. Зарегистрируйте приложение на `https://dev.hh.ru/admin` и укажите redirect URI,
   совпадающий с `HH_REDIRECT_URI` (по умолчанию
   `http://127.0.0.1:3000/api/platforms/hh/callback`).
2. Заполните в `.env`: `HH_CLIENT_ID`, `HH_CLIENT_SECRET`, `HH_REDIRECT_URI`.
3. Пользователь открывает в боте «Площадки» → hh.ru и переходит по ссылке
   `GET /api/platforms/hh/auth-url`; после подтверждения hh возвращает `code` на
   callback, токены сохраняются зашифрованными (`TOKEN_ENCRYPTION_KEY`).
4. Из `/resumes/mine` бот берёт список резюме: опубликованное выбирается
   автоматически, другое можно выбрать вручную. Без `hh_resume_id` отклики на hh
   не отправляются (статус `manual`).
5. Access-токен обновляется автоматически по `refresh_token`; если обновление не
   удалось, аккаунт помечается `expired` и его нужно подключить заново.

## API (кратко)

`/docs` — интерактивная документация. Авторизация: `Authorization: Bearer <JWT>`,
токен выдаёт `POST /api/auth/telegram` (подпись Telegram WebApp `initData` или
Login Widget; `ALLOW_DEV_AUTH=true` разрешает вход по `telegram_id` для локальной
разработки).

```
POST /api/auth/telegram          GET/PUT /api/profile        POST /api/profile/consent
GET  /api/platforms              POST /api/platforms/connect  DELETE /api/platforms/{name}
GET  /api/platforms/hh/auth-url  GET  /api/platforms/hh/callback
POST /api/resumes/generate       GET /api/resumes             DELETE /api/resumes/{id}
GET  /api/vacancies              GET /api/vacancies/{id}
POST /api/applications/send      GET /api/applications
GET  /api/limits                 GET /api/subscription        POST /api/subscription/cancel
GET  /api/plans                  GET /api/analytics           GET/PUT /api/settings/autoapply
POST /api/payments/create        GET /api/payments            POST /api/webhooks/payment
GET  /api/health
```

Вебхук платежа подписывается `X-Signature = HMAC-SHA256(raw_body, PAYMENT_WEBHOOK_SECRET)`,
подтверждение идемпотентно.

## Админ-панель

`/admin/login` — логин/пароль из `ADMIN_LOGIN`/`ADMIN_PASSWORD`, плюс TOTP,
если задан `ADMIN_TOTP_SECRET`. Разделы: дашборд (пользователи, отклики, платежи,
выручка, журнал), пользователи (поиск, блокировка, выдача тарифа), платежи, логи,
настройки (лимиты тарифов и промпты AI — применяются сразу).

## Тарифы

| Тариф | Цена | Отклики/день | AI-чат | Аналитика | Несколько резюме |
|---|---|---|---|---|---|
| Free | 0 ₽ | 5 | — | — | — |
| Pro | 990 ₽/мес | 50 | да | — | — |
| Premium | 2490 ₽/мес | 200 | да | да | да |

Тарифы заданы в `app/plans.py` и правятся из админки без перезапуска.

## Команды бота

`/start`, `/menu`, `/help`, `/profile`, `/resume`, `/vacancies`, `/applications`,
`/subscription`, `/settings`, `/reply`, `/cancel`, `/privacy`, `/stats` (админ).

## Безопасность

- Токены площадок шифруются AES-256-GCM (`TOKEN_ENCRYPTION_KEY`; иначе ключ
  выводится из `JWT_SECRET` — только для разработки).
- JWT с ограниченным сроком; админка — отдельная cookie-сессия + TOTP.
- Согласие на обработку данных (152-ФЗ) запрашивается до любой обработки профиля.
- Антифлуд в боте, дневные лимиты откликов, журналирование действий,
  идемпотентный вебхук платежей.

## Тесты

```bash
python -m pytest        # 115 тестов: домен, API, бот, OAuth hh.ru, платежи, админка, воркер
```

## Структура

```
app/
  main.py          точка входа FastAPI (lifespan: БД, бот, воркер)
  api/             routes.py (27 эндпоинтов), admin.py, payments.py, schemas.py, deps.py
  bot/             aiogram 3: handlers, keyboards, states, i18n, run
  services/        ai, applications, limits, payments, users, worker
  services/platforms/  hh, hh_oauth, superjob, trudvsem, demo
  templates/       Jinja2-шаблоны админки
  models.py        SQLAlchemy 2.0 (users, resumes, vacancies, applications, …)
tests/             pytest + httpx ASGI, 115 тестов
docs/              обложка, схема архитектуры, превью админки
```

## Ограничения реализации

- SuperJob и «Работа России» не предоставляют публичного API отклика: бот готовит
  письмо и отмечает отклик статусом `manual`.
- Отклик на hh.ru требует OAuth-токена и идентификатора резюме на стороне hh
  (`hh_resume_id` в `meta` подключённого аккаунта) — без них отклик тоже `manual`.
- Воркер автоотправки работает внутри API-процесса (asyncio). `REDIS_URL`
  зарезервирован под горизонтальное масштабирование и вынос очереди.

## Стек

Python 3.11 · FastAPI · aiogram 3.21 · SQLAlchemy 2.0 (SQLite / PostgreSQL) ·
Pydantic 2 · httpx · cryptography · Jinja2 · Docker Compose.
