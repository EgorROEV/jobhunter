# Acquire.com / Flippa — asset sale memo (EN)

**Reality check:** marketplaces for SaaS assets value a project by revenue multiples (roughly 2–4× annual profit). AutoResume has no users or revenue yet, so it belongs in the "starter project / code asset" tier — expect low interest there and use them mainly as a shop window. For a project without traction, Avito, FL.ru, Kwork and CodeCanyon convert much better.

## Listing headline

```
AutoResume — Telegram job-search bot + FastAPI backend (pre-revenue, full source)
```

## What is being sold

```
Full source code and all rights to AutoResume: a Telegram bot and FastAPI backend that automates job search and application sending.

Product scope:
• aiogram 3 bot — 13 commands, FSM onboarding, ru/en, anti-flood, 152-FZ consent.
• FastAPI backend — 27 endpoints, Telegram auth, plans, payments, signed webhook, analytics.
• Web admin panel — password + TOTP, users, payments, audit log, editable plan limits and AI prompts.
• Platform integrations — hh.ru (public search API + OAuth applications with resume picker), SuperJob, Work of Russia, local demo adapter.
• Infrastructure — Dockerfile, docker-compose, SQLite/PostgreSQL, 115 pytest tests, README, architecture diagram.

Stage: pre-revenue. No production users, no marketing spend, no contracts. The asset is a working, tested codebase ready for launch — value is measured by build cost and time-to-market, not by revenue.
```

## Build-cost justification (use in negotiation)

```
Estimated rebuild with a freelance team:
• Backend (27 endpoints, auth, payments): 3–4 weeks
• Bot (13 commands, FSM, localisation): 2 weeks
• Admin panel with TOTP and audit log: 1–2 weeks
• Platform integrations, OAuth, encryption: 2 weeks
• Tests and documentation (115 tests): 1–2 weeks
Total: ~9–12 weeks, roughly $6k–12k at mid-market freelance rates in RU.
```

## What the buyer gets

- Git repository with full history, source, README, `.env.example`, architecture diagram.
- Rights transfer agreement (exclusive purchase), no third-party code with viral licenses.
- Two weeks of installation support.

## Known limitations (state them up front — this builds trust)

- No revenue, no users, no paying customers.
- hh.ru applications require an approved dev.hh.ru app; approval takes up to 15 business days.
- SuperJob and Work of Russia have no public application API — those applications are prepared and marked manual.
- Auto-apply worker runs inside the API process; Redis is reserved for future horizontal scaling.

## Deal structure

1. Intro call and repository walkthrough (screen share).
2. Escrow (marketplace escrow or a simple milestone contract).
3. Payment, repository ownership transfer, secrets rotation.
4. Two weeks of support, then optional hourly rate.

## Notes

- Both platforms charge listing/success fees; terms change — verify in the seller dashboard.
- Expect "no traction" objections; counter with the test suite, admin panel and integrations as a build-cost argument.
- If you want a better price on these platforms, launch the bot with the demo platform and a landing page first: even modest traction changes the valuation model.
