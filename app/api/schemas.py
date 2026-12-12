"""Pydantic-схемы REST API (раздел 10 ТЗ)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class TelegramAuthIn(BaseModel):
    init_data: str | None = None
    telegram_id: int | None = None
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    auth_date: int | None = None
    hash: str | None = None

    @field_validator("telegram_id")
    @classmethod
    def _positive(cls, value: int | None) -> int | None:
        if value is not None and value <= 0:
            raise ValueError("telegram_id must be positive")
        return value


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ProfileIn(BaseModel):
    full_name: str | None = None
    email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = None
    city: str | None = None
    desired_position: str | None = None
    desired_salary: int | None = Field(default=None, ge=0)
    experience: str | None = None
    education: str | None = None
    skills: str | None = None
    languages: str | None = None
    portfolio: str | None = None


class ProfileOut(ProfileIn):
    id: int
    telegram_id: int
    username: str | None = None
    locale: str = "ru"
    consent: bool = False
    profile_complete: bool = False
    autoapply_enabled: bool = False
    autoapply_interval_minutes: int = 60
    created_at: datetime | None = None


class ConsentIn(BaseModel):
    consent: bool = True


class PlatformConnectIn(BaseModel):
    platform: str
    access_token: str | None = None
    refresh_token: str | None = None
    external_login: str | None = None
    meta: dict | None = None


class PlatformOut(BaseModel):
    platform: str
    title: str
    status: str
    is_demo: bool = False
    external_login: str | None = None
    connected_at: datetime | None = None
    supports_auto_apply: bool = True


class ResumeGenerateIn(BaseModel):
    vacancy_id: int | None = None
    count: int = Field(default=2, ge=1, le=3)
    style: str | None = None
    save: bool = True


class ResumeOut(BaseModel):
    id: int | None = None
    title: str
    content: str
    cover_letter: str | None = None
    source: str = "template"
    version: int = 1
    created_at: datetime | None = None


class ResumeBundleOut(BaseModel):
    resumes: list[ResumeOut]
    vacancy: dict | None = None
    match_score: int | None = None


class VacancyOut(BaseModel):
    id: int
    platform: str
    external_id: str
    title: str
    company: str | None = None
    salary: int | None = None
    currency: str = "RUB"
    url: str | None = None
    region: str | None = None
    employment: str | None = None
    schedule: str | None = None
    description: str | None = None


class ApplicationSendIn(BaseModel):
    vacancy_id: int
    resume_id: int | None = None
    cover_letter: str | None = None


class ApplicationOut(BaseModel):
    id: int
    status: str
    vacancy_id: int
    vacancy_title: str | None = None
    company: str | None = None
    error: str | None = None
    auto: bool = False
    sent_at: datetime | None = None
    created_at: datetime | None = None


class SubscriptionOut(BaseModel):
    plan: str
    title: str
    price_rub: int
    daily_limit: int
    used_today: int
    remaining_today: int
    ai_chat: bool
    analytics: bool
    multi_resume: bool
    status: str
    expires_at: str | None = None


class PaymentCreateIn(BaseModel):
    plan: str
    provider: str = "yookassa"


class LimitOut(BaseModel):
    limit: int
    used: int
    remaining: int
    exhausted: bool
    plan: str


class AutoApplyIn(BaseModel):
    enabled: bool
    interval_minutes: int | None = Field(default=None, ge=15, le=1440)
    filters: dict | None = None


class AutoApplyOut(BaseModel):
    enabled: bool
    interval_minutes: int
    filters: dict
    last_run_at: datetime | None = None


class PlaceholderOut(BaseModel):
    detail: str = "not implemented"
