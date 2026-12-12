"""AI-генерация резюме и сопроводительных писем (раздел 5.3 ТЗ).

При наличии ключа используется OpenAI-совместимый API, иначе — шаблонный
генератор, который работает офлайн и всегда доступен.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

import httpx

from app.config import Settings, settings as default_settings

logger = logging.getLogger(__name__)

DEFAULT_PROMPTS: dict[str, str] = {
    "resume": (
        "Ты карьерный консультант и пишешь резюме на русском языке. "
        "Составь {count} варианта резюме кандидата под вакансию. Каждый вариант: "
        "заголовок, краткое позиционирование, ключевые навыки, опыт с достижениями "
        "в цифрах, образование, языки. Только факты из профиля, ничего не выдумывай. "
        "Формат — обычный текст с разделами, без Markdown-таблиц."
    ),
    "cover_letter": (
        "Напиши короткое (до 1200 знаков) сопроводительное письмо на русском под вакансию "
        "«{vacancy_title}» в компании {company}. Свяжи опыт кандидата с требованиями "
        "вакансии, без воды и шаблонных фраз, в деловом тоне."
    ),
    "chat": (
        "Ты помощник соискателя в переписке с работодателем. Предложи 3 варианта ответа "
        "на сообщение, кратко и по делу, на русском языке."
    ),
}


@dataclass
class GeneratedResume:
    title: str
    content: str
    cover_letter: str | None = None
    source: str = "template"
    meta: dict = field(default_factory=dict)


class AIUnavailable(RuntimeError):
    pass


def _clean(value) -> str:
    return str(value).strip() if value not in (None, "") else ""


class AIService:
    """Генерация резюме. provider=None или отсутствие ключа → шаблонный режим."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None):
        self.settings = settings or default_settings
        self._client = client
        self._prompts = dict(DEFAULT_PROMPTS)

    # --- служебное ---------------------------------------------------
    @property
    def llm_enabled(self) -> bool:
        if self.settings.ai_force_template:
            return False
        if (self.settings.ai_provider or "none").lower() == "none":
            return False
        return bool(self.settings.ai_api_key)

    def set_prompts(self, prompts: dict[str, str] | None) -> None:
        if prompts:
            self._prompts.update({k: v for k, v in prompts.items() if v})

    def prompt(self, key: str) -> str:
        return self._prompts.get(key, DEFAULT_PROMPTS.get(key, ""))

    async def _chat(self, prompt: str, max_tokens: int = 1800) -> str:
        if not self.llm_enabled:
            raise AIUnavailable("LLM disabled")
        payload = {
            "model": self.settings.ai_model,
            "messages": [
                {"role": "system", "content": "Отвечай только по-русски, без выдуманных фактов."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.ai_api_key}",
            "Content-Type": "application/json",
        }
        url = self.settings.ai_base_url.rstrip("/") + "/chat/completions"
        client = self._client or httpx.AsyncClient(timeout=self.settings.ai_timeout)
        try:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        finally:
            if self._client is None:
                await client.aclose()

    # --- публичное API -----------------------------------------------
    async def generate_resumes(
        self,
        profile: dict,
        vacancy: dict | None = None,
        count: int = 2,
        style: str | None = None,
    ) -> list[GeneratedResume]:
        count = max(1, min(int(count or 1), 3))
        if self.llm_enabled:
            try:
                return await self._generate_with_llm(profile, vacancy, count, style)
            except (AIUnavailable, httpx.HTTPError, KeyError, ValueError) as exc:
                logger.warning("AI provider failed, falling back to templates: %s", exc)
        results = [
            self._template_resume(profile, vacancy, variant=i, style=style) for i in range(count)
        ]
        for item in results:
            item.cover_letter = self._template_cover_letter(profile, vacancy, style=style, variant=0)
        return results

    async def generate_cover_letter(self, profile: dict, vacancy: dict) -> str:
        if self.llm_enabled:
            try:
                prompt = self.prompt("cover_letter").format(
                    vacancy_title=vacancy.get("title", ""),
                    company=vacancy.get("company") or "работодатель",
                )
                text = await self._chat(
                    f"{prompt}\n\nПрофиль кандидата:\n{json.dumps(profile, ensure_ascii=False)}\n\n"
                    f"Вакансия:\n{json.dumps(vacancy, ensure_ascii=False)}",
                    max_tokens=700,
                )
                if text:
                    return text
            except (AIUnavailable, httpx.HTTPError, KeyError, ValueError) as exc:
                logger.warning("cover letter via LLM failed: %s", exc)
        return self._template_cover_letter(profile, vacancy)

    async def suggest_replies(
        self, profile: dict, employer_message: str, vacancy: dict | None = None
    ) -> list[str]:
        if self.llm_enabled:
            try:
                text = await self._chat(
                    f"{self.prompt('chat')}\n\nКандидат: {json.dumps(profile, ensure_ascii=False)}\n"
                    f"Вакансия: {json.dumps(vacancy or {}, ensure_ascii=False)}\n"
                    f"Сообщение работодателя: {employer_message}",
                    max_tokens=600,
                )
                return _split_variants(text)[:3]
            except (AIUnavailable, httpx.HTTPError, KeyError, ValueError) as exc:
                logger.warning("chat suggestions failed: %s", exc)
        return self._template_replies(profile, employer_message)

    @staticmethod
    def match_score(profile: dict, vacancy: dict) -> int:
        """Оценка соответствия профиля вакансии, 0–100 (эвристика по ключевым словам)."""
        skills = {
            token
            for token in re.findall(r"[\w+#.]{3,}", (profile.get("skills") or "").lower())
        }
        position = (profile.get("desired_position") or "").lower()
        vacancy_text = " ".join(
            str(vacancy.get(key) or "")
            for key in ("title", "description", "employment", "schedule")
        ).lower()
        if not vacancy_text.strip():
            return 0
        tokens = set(re.findall(r"[\w+#.]{3,}", vacancy_text))
        if not tokens:
            return 0
        hits = len(skills & tokens)
        position_bonus = 30 if position and position in vacancy_text else 0
        skill_ratio = hits / max(len(skills), 1)
        score = min(100, int(skill_ratio * 70) + position_bonus)
        if profile.get("desired_salary"):
            salary = vacancy.get("salary")
            if salary and isinstance(salary, (int, float)) and salary > 0:
                if salary >= profile["desired_salary"] * 0.85:
                    score += 10
        return max(0, min(100, score))

    # Обёртки шаблонного генератора (удобно подменять в тестах и расширениях)
    def _template_resume(self, profile, vacancy, variant=0, style=None):
        return _template_resume(profile, vacancy, variant=variant, style=style)

    def _template_cover_letter(self, profile, vacancy, style=None, variant=0):
        return _template_cover_letter(profile, vacancy, style=style, variant=variant)

    def _template_replies(self, profile, employer_message):
        return _template_replies(profile, employer_message)

    async def _generate_with_llm(
        self, profile: dict, vacancy: dict | None, count: int, style: str | None
    ) -> list[GeneratedResume]:
        body = (
            f"{self.prompt('resume').format(count=count)}\n\n"
            f"Стиль: {style or 'нейтральный деловой'}.\n"
            f"Профиль:\n{json.dumps(profile, ensure_ascii=False, indent=1)}\n\n"
            f"Вакансия:\n{json.dumps(vacancy or {}, ensure_ascii=False, indent=1)}\n\n"
            'Верни JSON-массив объектов {"title","content","cover_letter"} и ничего больше.'
        )
        text = await self._chat(body, max_tokens=2600)
        return _parse_resumes(text)


def _parse_resumes(text: str) -> list[GeneratedResume]:
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON array in model output")
    data = json.loads(match.group(0))
    result: list[GeneratedResume] = []
    for item in data:
        if not isinstance(item, dict) or not item.get("content"):
            continue
        result.append(
            GeneratedResume(
                title=str(item.get("title") or "Резюме"),
                content=str(item["content"]).strip(),
                cover_letter=(str(item.get("cover_letter")).strip() if item.get("cover_letter") else None),
                source="ai",
            )
        )
    if not result:
        raise ValueError("empty model output")
    return result


def _split_variants(text: str) -> list[str]:
    parts = re.split(r"\n\s*(?:\d+[.)]|[-–—])\s+", text)
    variants = [p.strip() for p in parts if len(p.strip()) > 15]
    return variants or [text.strip()]


def _experience_lines(experience: str) -> list[str]:
    lines = [line.strip(" •\t") for line in re.split(r"[\n;]+", experience or "") if line.strip()]
    return lines


def _template_resume(
    profile: dict, vacancy: dict | None, variant: int = 0, style: str | None = None
) -> GeneratedResume:
    vacancy = vacancy or {}
    name = _clean(profile.get("full_name")) or "Кандидат"
    position = _clean(profile.get("desired_position")) or _clean(vacancy.get("title")) or "Специалист"
    company = _clean(vacancy.get("company"))
    skills = [s.strip() for s in re.split(r"[,;\n]+", _clean(profile.get("skills"))) if s.strip()]
    matched = [s for s in skills if s.lower() in (vacancy.get("description") or "").lower()]
    focus = matched[:4] or skills[:4]
    emphasis = [
        "ориентирован на результат и измеримые метрики",
        "силён в кросс-функциональной коммуникации",
        "быстро погружается в новые домены",
    ][variant % 3]

    contacts = " | ".join(
        part
        for part in (
            _clean(profile.get("email")),
            _clean(profile.get("phone")),
            _clean(profile.get("city")),
            _clean(profile.get("portfolio")),
        )
        if part
    )

    lines = [f"{name}", position, contacts, ""]
    if vacancy.get("title"):
        lines.append(f"Цель: позиция «{vacancy['title']}»" + (f" в {company}" if company else ""))
    if profile.get("desired_salary"):
        lines.append(f"Ожидания по доходу: от {profile['desired_salary']} ₽")
    lines.append("")
    lines.append("КРАТКО О СЕБЕ")
    summary = (
        f"Специалист в области «{position}» с опытом "
        f"{'более 3 лет' if (profile.get('experience') or '').count(' ') > 8 else 'в практических проектах'}. "
        f"{emphasis.capitalize()}."
    )
    if company:
        summary += f" Заинтересован в задачах компании {company}."
    lines += [summary, ""]

    if focus:
        lines.append("КЛЮЧЕВЫЕ НАВЫКИ")
        lines += [" • " + s.capitalize() for s in focus]
        if len(skills) > len(focus):
            lines += [" • " + s.capitalize() for s in skills[len(focus):len(focus) + 6]]
        lines.append("")

    experience = _experience_lines(_clean(profile.get("experience")))
    lines.append("ОПЫТ РАБОТЫ")
    if experience:
        lines += experience[:8]
    else:
        lines.append("Опыт не заполнен — добавьте его в профиле, и резюме станет точнее.")
    lines.append("")

    if profile.get("education"):
        lines += ["ОБРАЗОВАНИЕ", _clean(profile["education"]), ""]
    if profile.get("languages"):
        lines += ["ЯЗЫКИ", _clean(profile["languages"]), ""]
    if profile.get("portfolio"):
        lines += ["ПОРТФОЛИО", _clean(profile["portfolio"]), ""]

    title = f"Резюме — {position}"
    if variant:
        title += f" (вариант {variant + 1})"
    return GeneratedResume(
        title=title,
        content="\n".join(lines).strip(),
        source="template",
        meta={"variant": variant, "style": style or "neutral", "match": AIService.match_score(profile, vacancy)},
    )


def _template_cover_letter(
    profile: dict, vacancy: dict | None, style: str | None = None, variant: int = 0
) -> str:
    vacancy = vacancy or {}
    name = _clean(profile.get("full_name")) or "Кандидат"
    position = _clean(vacancy.get("title")) or _clean(profile.get("desired_position")) or "вакансию"
    company = _clean(vacancy.get("company")) or "вашей компании"
    skills = [s.strip() for s in re.split(r"[,;\n]+", _clean(profile.get("skills"))) if s.strip()]
    matched = [s for s in skills if s.lower() in (vacancy.get("description") or "").lower()]
    highlight = ", ".join((matched or skills)[:3])
    experience = _clean(profile.get("experience")).split("\n")[0][:200]

    text = (
        f"Здравствуйте!\n\n"
        f"Меня заинтересовала вакансия «{position}» в {company}. "
        f"Мой опыт напрямую связан с задачами из описания"
    )
    if highlight:
        text += f": {highlight}."
    else:
        text += "."
    if experience:
        text += f"\n\nКратко о релевантном опыте: {experience}."
    text += (
        "\n\nБуду рад обсудить, как могу помочь команде, и ответить на вопросы. "
        f"Готов к созвону в удобное время.\n\nС уважением,\n{name}"
    )
    return text


def _template_replies(profile: dict, employer_message: str) -> list[str]:
    message = (employer_message or "").lower()
    base = [
        "Спасибо за сообщение! Готов обсудить детали — когда вам удобно созвониться?",
        "Благодарю за интерес к моей кандидатуре. Могу прислать примеры работ и ответить на вопросы.",
        "Добрый день! Уточните, пожалуйста, формат работы и ожидания по задачам на первые месяцы.",
    ]
    if any(word in message for word in ("собес", "интервью", "созвон", "встреч")):
        return [
            "Спасибо, готов к собеседованию. Удобны будни после 15:00 — подтвердите, пожалуйста, время.",
            "Отлично, подтверждаю. Пришлите, пожалуйста, ссылку на встречу и имя собеседующего.",
            "Спасибо за приглашение! Подскажите формат: онлайн или офис, и сколько времени займёт встреча.",
        ]
    if any(word in message for word in ("зарплат", "оклад", "доход", "вилк")):
        desired = profile.get("desired_salary")
        expected = f"Мои ожидания — от {desired} ₽." if desired else "Ожидания обсудим на созвоне."
        return [
            f"{expected} Готов обсудить структуру дохода и бонусы.",
            "Ориентируюсь на рынок для этой роли. Скажите, какая вилка заложена в бюджет?",
            "Готов обсудить компенсацию детально на созвоне, исходя из задач и зоны ответственности.",
        ]
    return base
