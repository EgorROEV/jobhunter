"""REST API: авторизация, профиль, резюме, вакансии, отклики, тарифы."""
from __future__ import annotations


async def test_health(client):
    response = await client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["ai_llm"] is False  # в тестах шаблонный режим


async def test_auth_requires_payload(client):
    response = await client.post("/api/auth/telegram", json={})
    assert response.status_code == 401


async def test_auth_dev_returns_token(client):
    response = await client.post(
        "/api/auth/telegram", json={"telegram_id": 777, "username": "tester"}
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


async def test_protected_endpoint_rejects_without_token(client):
    response = await client.get("/api/profile")
    assert response.status_code == 401
    response = await client.get("/api/profile", headers={"Authorization": "Bearer broken"})
    assert response.status_code == 401


async def test_profile_update_and_read(client, auth_headers):
    payload = {
        "full_name": "Мария Орлова",
        "email": "maria@example.com",
        "desired_position": "Продакт-менеджер",
        "desired_salary": 250000,
        "skills": "Аналитика, SQL, A/B тесты",
    }
    response = await client.put("/api/profile", json=payload, headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_name"] == "Мария Орлова"
    assert body["profile_complete"] is True

    read = await client.get("/api/profile", headers=auth_headers)
    assert read.json()["desired_salary"] == 250000


async def test_profile_validates_email(client, auth_headers):
    response = await client.put(
        "/api/profile", json={"email": "not-an-email"}, headers=auth_headers
    )
    assert response.status_code == 422


async def test_consent_is_recorded(client, auth_headers):
    response = await client.post("/api/profile/consent", json={"consent": True}, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["consent"] is True


async def test_resume_requires_complete_profile(client, auth_headers):
    response = await client.post("/api/resumes/generate", json={"count": 1}, headers=auth_headers)
    assert response.status_code == 400
    assert "профиль" in response.json()["detail"].lower()


async def test_resume_generation_free_plan_single_variant(client, auth_headers):
    await client.put(
        "/api/profile",
        json={
            "full_name": "Олег Кузнецов",
            "email": "oleg@example.com",
            "desired_position": "DevOps-инженер",
            "skills": "Kubernetes, Terraform, CI/CD",
            "experience": "3 года поддержки инфраструктуры",
        },
        headers=auth_headers,
    )
    response = await client.post(
        "/api/resumes/generate", json={"count": 3}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["resumes"]) == 1  # Free: одно резюме
    assert body["resumes"][0]["id"]
    assert "DevOps" in body["resumes"][0]["content"]

    listing = await client.get("/api/resumes", headers=auth_headers)
    assert len(listing.json()) == 1

    resume_id = body["resumes"][0]["id"]
    deleted = await client.delete(f"/api/resumes/{resume_id}", headers=auth_headers)
    assert deleted.status_code == 204


async def test_vacancies_search_and_detail(client, auth_headers):
    response = await client.get("/api/vacancies?query=python&limit=3", headers=auth_headers)
    assert response.status_code == 200
    vacancies = response.json()
    assert 1 <= len(vacancies) <= 3
    assert all(v["title"] for v in vacancies)

    detail = await client.get(f"/api/vacancies/{vacancies[0]['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["external_id"]


async def test_application_send_and_history(client, auth_headers):
    await client.put(
        "/api/profile",
        json={
            "full_name": "Ирина Волкова",
            "email": "irina@example.com",
            "desired_position": "QA-инженер",
            "skills": "pytest, Playwright, API",
        },
        headers=auth_headers,
    )
    vacancies = (await client.get("/api/vacancies?limit=1", headers=auth_headers)).json()
    vacancy_id = vacancies[0]["id"]

    response = await client.post(
        "/api/applications/send", json={"vacancy_id": vacancy_id}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "sent"
    assert body["vacancy_title"]

    history = (await client.get("/api/applications", headers=auth_headers)).json()
    assert len(history) == 1
    assert history[0]["status"] == "sent"

    limits = (await client.get("/api/limits", headers=auth_headers)).json()
    assert limits["used"] == 1
    assert limits["limit"] == 5
    assert limits["remaining"] == 4


async def test_daily_limit_enforced_with_429(client, auth_headers):
    await client.put(
        "/api/profile",
        json={
            "full_name": "Тест Лимитов",
            "email": "limit@example.com",
            "desired_position": "Разработчик",
        },
        headers=auth_headers,
    )
    seen: dict[int, dict] = {}
    for query in ("python", "инженер", "аналитик", "менеджер", "разработчик"):
        payload = (
            await client.get(f"/api/vacancies?query={query}&limit=10", headers=auth_headers)
        ).json()
        for vacancy in payload:
            seen.setdefault(vacancy["id"], vacancy)
    vacancies = list(seen.values())
    assert len(vacancies) >= 6

    statuses = []
    for vacancy in vacancies[:6]:
        response = await client.post(
            "/api/applications/send", json={"vacancy_id": vacancy["id"]}, headers=auth_headers
        )
        statuses.append(response.status_code)
    assert statuses[:5] == [200] * 5
    assert statuses[5] == 429
    assert "лимит" in (await client.post(
        "/api/applications/send", json={"vacancy_id": vacancies[5]["id"]}, headers=auth_headers
    )).json()["detail"].lower()


async def test_subscription_and_plans(client, auth_headers):
    info = (await client.get("/api/subscription", headers=auth_headers)).json()
    assert info["plan"] == "free"
    assert info["daily_limit"] == 5

    plans = (await client.get("/api/plans")).json()
    assert [p["code"] for p in plans] == ["free", "pro", "premium"]
    assert plans[1]["price_rub"] == 990


async def test_analytics_requires_premium(client, auth_headers):
    response = await client.get("/api/analytics", headers=auth_headers)
    assert response.status_code == 403


async def test_autoapply_settings_roundtrip(client, auth_headers):
    response = await client.put(
        "/api/settings/autoapply",
        json={"enabled": True, "interval_minutes": 90, "filters": {"text": "python"}},
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert body["interval_minutes"] == 90

    read = (await client.get("/api/settings/autoapply", headers=auth_headers)).json()
    assert read["filters"] == {"text": "python"}


async def test_platforms_connect_and_disconnect(client, auth_headers):
    response = await client.post(
        "/api/platforms/connect",
        json={"platform": "demo", "external_login": "demo-user"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["platform"] == "demo"

    listing = (await client.get("/api/platforms", headers=auth_headers)).json()
    assert len(listing) == 1
    assert listing[0]["is_demo"] is True

    bad = await client.post(
        "/api/platforms/connect", json={"platform": "nope"}, headers=auth_headers
    )
    assert bad.status_code == 400

    removed = await client.delete("/api/platforms/demo", headers=auth_headers)
    assert removed.status_code == 204
    assert (await client.get("/api/platforms", headers=auth_headers)).json() == []


async def test_openapi_schema_is_served(client):
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in ("/api/auth/telegram", "/api/resumes/generate", "/api/applications/send"):
        assert path in paths
