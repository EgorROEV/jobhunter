# CodeCanyon — English item page

**Category:** PHP/Python Scripts → Bots (or "Applications → Bot builders")
**Item type:** Full source code, non-exclusive and exclusive options
**Suggested price:** $59 regular / $399 extended (use in a resold product)
**Preview image:** `docs/sale/avito-cover.png` (590×300 thumbnail crops well)
**Screenshots:** `docs/sale/avito-features.png`, `avito-quality.png`, `docs/architecture.png`, admin previews (see `make-screenshots.ps1`)

## Item title

```
AutoResume — Telegram Job Search Bot with hh.ru OAuth and FastAPI Admin
```

## Item description

```
AutoResume is a production-ready Telegram bot with a FastAPI backend for job-search automation. Users fill a profile, get a resume and a cover letter tailored to a vacancy, search vacancies, and send applications with plan-based daily limits.

The package includes the bot, the REST API, the web admin panel, subscription plans, a payment flow with a signed webhook, and a hh.ru OAuth integration for sending applications on behalf of the user.

MAIN FEATURES

• Telegram bot (aiogram 3): 13 commands, FSM onboarding, platform menu, anti-flood, Russian and English localisation, 152-FZ consent.
• REST API (FastAPI, 27 endpoints): Telegram WebApp auth, profile, resumes, vacancies, applications, limits, subscriptions, payments, analytics, health check.
• Web admin panel: password + TOTP, dashboard, users, payments, audit log, editable plan limits and AI prompts.
• Plans Free / Pro / Premium with daily application limits and AI chat.
• Platforms: hh.ru (public search API, OAuth for applications, resume picker), SuperJob, Work of Russia and a local demo adapter.
• AI generation with a template fallback so the product works without an LLM key.
• Auto-apply worker with jittered intervals, application statuses and history.

TECHNICAL DETAILS

Python 3.11, FastAPI, aiogram 3.21, SQLAlchemy 2.0 (SQLite/PostgreSQL), Pydantic 2, httpx, cryptography, Jinja2, Docker Compose. Platform tokens are encrypted with AES-256-GCM; JWT is short-lived; payment webhook is HMAC-signed and idempotent. 115 pytest tests included.

INSTALLATION

pip install -r requirements.txt, copy .env.example to .env, set BOT_TOKEN, run npm start for the API and python -m app.bot.run for the bot — or docker compose up. README covers hh.ru app registration and the OAuth callback.

WHAT YOU GET

Full source code, README, .env.example, architecture diagram, Dockerfile and docker-compose. No minified or obfuscated files.

REQUIREMENTS

A server with Python 3.11 or Docker, a Telegram bot token. For hh.ru applications: an approved app at dev.hh.ru and resume selection in the bot. SuperJob and Work of Russia do not expose application APIs — the bot prepares the cover letter and marks the application as manual.
```

## Required sections before submitting

- **Changelog:** create `CHANGELOG.md` with `1.0.0 — initial release: bot, API, admin, payments, hh.ru OAuth, tests`.
- **Documentation:** Envato reviewers expect a documentation file **inside the package** — copy the README plus `docs/architecture.png` into `documentation/`.
- **Screenshots:** at least 4–6 clear images; run `docs/sale/make-screenshots.ps1` outside the sandbox.
- **Support policy:** "Support covers installation and bug fixes; custom features are quoted separately."
- **Third-party licenses:** list FastAPI, aiogram, SQLAlchemy, httpx, cryptography (MIT/BSD/Apache) and note that hh.ru API usage follows hh.ru terms.

## Review risks

- Envato rejects items that require a reviewer's private account for the main feature; the demo adapter solves this — mention that the demo platform works with no keys.
- Explicit statements about bypassing platform rules (hh.ru anti-bot) would be rejected — keep the copy focused on the official API.
- Any secret in the package or demo data with real personal data is a hard rejection — ship a clean database and `.env.example` only.
