# AutoResume — Telegram-бот автоматизации поиска работы

Реализация ТЗ «AutoResume»: Telegram-бот + REST API + админ-панель. Бот собирает
профиль, генерирует резюме и сопроводительное письмо под конкретную вакансию,
ищет вакансии и отправляет отклики на hh.ru, SuperJob и «Работа России»,
соблюдает дневные лимиты по тарифу и умеет работать в режиме автоотправки.

## Что внутри

| Компонент | Файлы | Назначение |
|---|---|---|
| Бот | `app/bot/` | aiogram 3: команды, FSM-диалоги, кнопки, ru/en |
| API | `app/main.py`, `app/api/` | FastAPI: профиль, резюме, вакансии, отклики, подписки, вебхуки, аналитика |
| Админка | `app/api/admin.py`, `app/templates/` | вход с паролем и TOTP, статистика, пользователи, платежи, логи, промпты и лимиты |
| Домен | `app/services/` | AI-генерация, лимиты, площадки, отклики, платежи, воркер |
| Данные | `app/models.py`, `app/db.py` | SQLAlchemy 2.0: SQLite по умолчанию, PostgreSQL через `DATABASE_URL` |

## Быстрый старт

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # заполните BOT_TOKEN и секреты
npm start                       # API на http://127.0.0.1:3000
python -m app.bot.run           # бот (long polling)
```

`npm start` запускает `uvicorn app.main:app` на порту 3000. Без npm:
`uvicorn app.main:app --host 0.0.0.0 --port 3000`.

Без `BOT_TOKEN` бот не стартует, но API, админка и все тесты работают.
`BOT_RUN_WITH_API=true` запускает бота в одном процессе с API.

Полный стек в Docker (PostgreSQL + Redis + API + бот):

```bash
export POSTGRES_PASSWORD=... BOT_TOKEN=...
docker compose up --build
```

## Режимы без внешних ключей

- **AI**: если `AI_API_KEY` не задан (или провайдер вернул ошибку), резюме и письма
  собираются шаблонным генератором из фактов профиля — бот остаётся рабочим.
- **Площадки**: `hh` ищет по открытому API hh.ru; `superjob` требует
  `SUPERJOB_API_KEY`; «Работа России» использует открытые данные. Демо-площадка
  (`demo`) даёт локальные вакансии и полноценные отклики — на ней можно пройти
  весь сценарий без сети и аккаунтов.
- **Платежи**: без `TELEGRAM_PAYMENT_TOKEN`/ЮKassa бот создаёт платёж в статусе
  `pending` и предлагает выдать доступ вручную из админки.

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
GET  /api/platforms/hh/auth-url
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
если задан `ADMIN_TOTP_SECRET`. Разделы: дашборд (пользователи, отклики,
платежи, выручка, журнал), пользователи (поиск, блокировка, выдача тарифа),
платежи, логи, настройки (лимиты тарифов и промпты AI — применяются сразу).

## Тарифы

| Тариф | Цена | Отклики/день | AI-чат | Аналитика | Несколько резюме |
|---|---|---|---|---|---|
| Free | 0 ₽ | 5 | — | — | — |
| Pro | 990 ₽/мес | 50 | да | — | — |
| Premium | 2490 ₽/мес | 200 | да | да | да |

## Команды бота

`/start`, `/menu`, `/help`, `/profile`, `/resume`, `/vacancies`, `/applications`,
`/subscription`, `/settings`, `/reply`, `/cancel`, `/privacy`, `/stats` (админ).

## Безопасность

- Токены площадок шифруются AES-256-GCM (`TOKEN_ENCRYPTION_KEY`, иначе ключ
  выводится из `JWT_SECRET` — только для разработки).
- JWT с ограниченным сроком; админка — отдельная cookie-сессия + TOTP.
- Согласие на обработку данных (152-ФЗ) запрашивается до любой обработки профиля.
- Антифлуд в боте, дневные лимиты откликов, журналирование действий.

## Тесты

```bash
python -m pytest        # 102 теста: домен, API, бот, платежи, админка, воркер
```

## Ограничения реализации

- SuperJob и «Работа России» не предоставляют публичного API отклика: бот
  готовит письмо и отмечает отклик статусом `manual`.
- Отклик на hh.ru требует OAuth-токена и идентификатора резюме на стороне hh
  (`hh_resume_id` в `meta` подключённого аккаунта) — без них отклик тоже `manual`.
- Воркер автоотправки работает внутри API-процесса (asyncio). `REDIS_URL`
  зарезервирован под горизонтальное масштабирование и вынос очереди.
