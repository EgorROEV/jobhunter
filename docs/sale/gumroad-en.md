# Gumroad — English product page

**Product type:** Software / Source code (digital download)
**Price:** $149 license, $399 with deployment call
**Cover:** `docs/sale/avito-cover.png` · **Gallery:** `avito-features.png`, `avito-quality.png`, `docs/architecture.png`

## Product name

```
AutoResume — Telegram job-search bot with hh.ru OAuth and admin panel
```

## Short description (tagline)

```
Ready-to-run Telegram bot + FastAPI backend: AI resumes, job search on hh.ru, applications, plans, payments and an admin panel. 115 tests, Docker.
```

## Full description

```
AutoResume is a complete product for launching a job-search automation service inside Telegram.

WHAT IT DOES

• The bot collects a user profile, generates a resume and a cover letter tailored to a specific vacancy (LLM or template fallback), searches vacancies on hh.ru, SuperJob and "Work of Russia", and sends applications with per-day plan limits. An auto-apply worker handles the queue.
• Platforms: hh.ru (public search API, OAuth for applications, resume picker, AES-256-GCM token storage), SuperJob, Work of Russia, and a local demo platform that exercises the whole flow without any external key.

WHAT'S INSIDE

• aiogram 3 bot: 13 commands, FSM dialogs, anti-flood, ru/en localisation, 152-FZ consent flow.
• FastAPI backend: 27 endpoints — Telegram auth, profile, resumes, vacancies, applications, limits, subscriptions, payments, analytics, signed payment webhook.
• Admin panel: password + TOTP login, dashboard, users (block, grant plan), payments, audit log, editable plan limits and AI prompts without restart.
• Plans Free / Pro / Premium with daily application limits and AI chat.
• Dockerfile + docker-compose, .env.example, architecture diagram, README.

QUALITY

115 automated tests (pytest) covering domain logic, API, bot handlers, hh.ru OAuth, payments, admin panel and the auto-apply worker. SQLAlchemy 2.0 on SQLite out of the box, PostgreSQL via DATABASE_URL. Secrets are never hardcoded; platform tokens are encrypted at rest.

REQUIREMENTS

Python 3.11 or Docker, a bot token from @BotFather. For hh.ru applications you need an approved app at dev.hh.ru (review takes up to 15 business days) and a resume id on the user's account; until then search, the demo platform and manual applications work.

LICENSE

Use in your own and client projects, modification allowed, resale of the code as a standalone product is not. Two weeks of installation support by email/messaging.
```

## Gumroad settings

- **License:** "Standard license" with the text above; add a second tier "Extended license (resale in a product)" at a higher price if you want that option.
- **Content:** zip with source, README, `.env.example`, architecture PNG. No `.env`, no database file.
- **Tags:** telegram bot, aiogram, fastapi, job search, hh.ru, saas, boilerplate.
- **Refund policy:** state it explicitly (Gumroad requires a policy) — e.g. no refunds on digital goods.

## Notes

- Gumroad payouts to Russian sellers are restricted; check your country/payout options, or use Digiseller for RU payouts and Gumroad for international buyers via an intermediary.
- Keep the English text free of "guaranteed income" claims — Gumroad flags them.
