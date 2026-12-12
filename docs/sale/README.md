# Комплект для продажи

| Файл | Для чего |
|---|---|
| `avito-cover.png` | Обложка объявления 1200×900 |
| `avito-features.png` | Карточка «Что внутри проекта» |
| `avito-quality.png` | Карточка «Качество и стек» |
| `avito-exclusive.md` | Avito: эксклюзивная продажа (69 000 ₽) |
| `avito-license.md` | Avito: лицензия (14 900 ₽ + установка) |
| `fl.md` | FL.ru: готовое решение + услуги доработки |
| `kwork.md` | Kwork: кворк с тремя пакетами |
| `digiseller.md` | Digiseller: карточка цифрового товара |
| `telegram-post.md` | Пост для Telegram-барахолок и каналов |
| `gumroad-en.md` | Gumroad: англоязычная страница товара |
| `codecanyon-en.md` | CodeCanyon: англоязычная карточка + требования ревью |
| `acquire-memo-en.md` | Acquire.com / Flippa: меморандум о продаже актива (без выручки) |
| `make-screenshots.ps1` | Снимает PNG-скриншоты админки из `docs/preview` |

## Порядок действий

1. Перевыпустить `BOT_TOKEN`, `JWT_SECRET`, `TOKEN_ENCRYPTION_KEY`, `ADMIN_PASSWORD`; убрать `.env` из истории репозитория.
2. `powershell -ExecutionPolicy Bypass -File docs/sale/make-screenshots.ps1` — снять скриншоты админки (нужен Chrome или Edge, вне песочницы агента).
3. Записать демо-видео 30–60 секунд: `/start` → профиль → резюме → отклик на демо-площадке.
4. Публиковать в порядке: Avito (2 объявления) → Telegram-чаты → Kwork → Digiseller → CodeCanyon/Gumroad → Acquire/Flippa.
5. Везде указывать цену сразу и держать один нейтральный ответ на вопрос «почему продаёте».

## Что не входит в продажу

- Аккаунт hh.ru и одобренное приложение на dev.hh.ru (покупатель оформляет сам).
- Реальные платёжные ключи и токен бота.
- Данные пользователей из рабочей базы — передаётся пустая база.
