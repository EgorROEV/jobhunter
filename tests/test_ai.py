"""AI-сервис: шаблонный режим, промпты, оценка соответствия."""
from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.services.ai import AIService, GeneratedResume

PROFILE = {
    "full_name": "Анна Смирнова",
    "desired_position": "Backend-разработчик",
    "email": "anna@example.com",
    "phone": "+79990001122",
    "city": "Москва",
    "desired_salary": 200000,
    "skills": "Python, FastAPI, PostgreSQL, Docker",
    "experience": "2021–2024 Backend-разработчик в финтехе\nУскорила API на 40%",
    "education": "МГТУ им. Баумана, прикладная математика",
    "languages": "Русский — родной, английский — B2",
    "portfolio": "github.com/anna",
}

VACANCY = {
    "title": "Python-разработчик",
    "company": "Северный Код",
    "description": "Ищем инженера: Python, FastAPI, PostgreSQL. Опыт с Docker.",
    "salary": 220000,
}


def _service(**overrides) -> AIService:
    defaults = {
        "ai_provider": "none",
        "ai_api_key": None,
        "ai_force_template": True,
    }
    defaults.update(overrides)
    return AIService(Settings(**defaults))


async def test_template_resume_contains_profile_facts():
    resumes = await _service().generate_resumes(PROFILE, VACANCY, count=2)
    assert len(resumes) == 2
    for item in resumes:
        assert isinstance(item, GeneratedResume)
        assert "Анна Смирнова" in item.content
        assert "Python" in item.content
        assert item.cover_letter and "Северный Код" in item.cover_letter
    titles = {item.title for item in resumes}
    assert len(titles) == 2


async def test_template_does_not_invent_employers():
    resumes = await _service().generate_resumes(PROFILE, None, count=1)
    content = resumes[0].content
    assert "Навыки не заполнены" not in content
    assert "Опыт не заполнен" not in content


async def test_cover_letter_mentions_matched_skills():
    letter = await _service().generate_cover_letter(PROFILE, VACANCY)
    assert "Python-разработчик" in letter
    assert "Анна" in letter
    assert len(letter) < 2000


async def test_match_score_bounds_and_relevance():
    high = AIService.match_score(PROFILE, VACANCY)
    low = AIService.match_score(
        {"desired_position": "Бухгалтер", "skills": "1С, Excel"},
        {"title": "Сварщик", "description": "Сварка металлоконструкций"},
    )
    assert 0 <= low < high <= 100


async def test_llm_failure_falls_back_to_template():
    settings = Settings(
        ai_provider="openai", ai_api_key="sk-test", ai_base_url="http://127.0.0.1:9/v1", ai_timeout=0.2
    )
    service = AIService(settings)
    resumes = await service.generate_resumes(PROFILE, VACANCY, count=1)
    assert resumes[0].source == "template"
    assert "Анна Смирнова" in resumes[0].content


async def test_llm_response_is_parsed():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer sk-test"
        payload = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '[{"title": "Резюме AI", "content": "Текст резюме", '
                            '"cover_letter": "Письмо"}]'
                        )
                    }
                }
            ]
        }
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        service = AIService(
            Settings(ai_provider="openai", ai_api_key="sk-test", ai_force_template=False),
            client=client,
        )
        resumes = await service.generate_resumes(PROFILE, VACANCY, count=1)
    assert resumes[0].source == "ai"
    assert resumes[0].title == "Резюме AI"
    assert resumes[0].cover_letter == "Письмо"


async def test_prompts_are_customizable():
    service = _service()
    service.set_prompts({"cover_letter": "Пиши по-английски"})
    assert service.prompt("cover_letter") == "Пиши по-английски"
    assert service.prompt("resume")  # дефолтный промпт не потерян


async def test_reply_suggestions_follow_context():
    interview = await _service().suggest_replies(PROFILE, "Приглашаем на собеседование в четверг")
    assert len(interview) == 3
    assert any("собесед" in reply.lower() or "встреч" in reply.lower() for reply in interview)

    salary = await _service().suggest_replies(PROFILE, "Какие у вас ожидания по зарплате?")
    assert len(salary) == 3
    assert any("200000" in reply for reply in salary)
