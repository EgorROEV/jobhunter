"""Веб-админ-панель (раздел 13 ТЗ): JWT-cookie, пароль + TOTP, статистика."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
from sqlalchemy import func, select

from app.api.deps import DBSession
from app.config import settings
from app.models import AppSetting, Application, LogEntry, Payment, User
from app.plans import PLAN_ORDER, PLANS
from app.security import (
    check_admin_credentials,
    create_access_token,
    decode_token,
    verify_totp,
)
from app.services import limits
from app.services.ai import DEFAULT_PROMPTS

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
COOKIE = "autoresume_admin"


def require_admin(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(status_code=307, headers={"Location": "/admin/login"})
    try:
        payload = decode_token(token)
    except ValueError:
        raise HTTPException(status_code=307, headers={"Location": "/admin/login"}) from None
    if payload.get("role") != "admin":
        raise HTTPException(status_code=307, headers={"Location": "/admin/login"})
    return payload


@router.get("", include_in_schema=False)
async def admin_root() -> RedirectResponse:
    return RedirectResponse("/admin/dashboard")


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "login.html", {"error": None, "totp_required": bool(settings.admin_totp_secret)}
    )


@router.post("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_submit(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    code: str = Form(default=""),
) -> HTMLResponse:
    if not check_admin_credentials(login, password):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Неверный логин или пароль", "totp_required": bool(settings.admin_totp_secret)},
            status_code=401,
        )
    if not verify_totp(code):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Неверный код двухфакторной аутентификации", "totp_required": True},
            status_code=401,
        )
    token = create_access_token(login, role="admin", ttl_minutes=120)
    response = RedirectResponse("/admin/dashboard", status_code=303)
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=7200)
    return response


@router.get("/logout", include_in_schema=False)
async def logout() -> RedirectResponse:
    response = RedirectResponse("/admin/login", status_code=303)
    response.delete_cookie(COOKIE)
    return response


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def dashboard(request: Request, session: DBSession) -> HTMLResponse:
    require_admin(request)
    since = datetime.now(timezone.utc) - timedelta(days=7)
    users_total = await session.scalar(select(func.count()).select_from(User)) or 0
    users_new = (
        await session.scalar(select(func.count()).select_from(User).where(User.created_at >= since))
        or 0
    )
    applications_total = await session.scalar(select(func.count()).select_from(Application)) or 0
    sent_today = await session.scalar(
        select(func.count())
        .select_from(Application)
        .where(Application.sent_at >= datetime.now(timezone.utc).replace(hour=0, minute=0, second=0))
    ) or 0
    revenue = await session.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "succeeded")
    ) or 0
    paid_users = (
        await session.scalar(
            select(func.count())
            .select_from(Payment)
            .where(Payment.status == "succeeded")
            .distinct()
        )
        or 0
    )
    recent_logs = (
        await session.scalars(select(LogEntry).order_by(LogEntry.created_at.desc()).limit(20))
    ).all()
    recent_payments = (
        await session.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(10))
    ).all()
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "stats": {
                "users_total": users_total,
                "users_new": users_new,
                "applications_total": applications_total,
                "sent_today": sent_today,
                "revenue": round(float(revenue), 2),
                "paid_users": paid_users,
            },
            "logs": recent_logs,
            "payments": recent_payments,
        },
    )


@router.get("/users", response_class=HTMLResponse, include_in_schema=False)
async def users_page(
    request: Request, session: DBSession, q: str = Query(default="")
) -> HTMLResponse:
    require_admin(request)
    stmt = select(User).order_by(User.created_at.desc()).limit(100)
    if q:
        like = f"%{q}%"
        stmt = (
            select(User)
            .where(
                (User.username.ilike(like))
                | (User.full_name.ilike(like))
                | (User.email.ilike(like))
                | (User.desired_position.ilike(like))
            )
            .limit(100)
        )
    users = (await session.scalars(stmt)).all()
    rows = []
    for user in users:
        status_ = await limits.get_status(session, user)
        plan = await limits.active_plan(session, user)
        rows.append({"user": user, "plan": plan.code, "limit": status_.limit, "used": status_.used})
    return templates.TemplateResponse(
        request, "users.html", {"rows": rows, "q": q}
    )


@router.post("/users/{user_id}/toggle-block", include_in_schema=False)
async def toggle_block(user_id: int, request: Request, session: DBSession) -> RedirectResponse:
    require_admin(request)
    user = await session.get(User, user_id)
    if user:
        user.is_blocked = not user.is_blocked
        await session.commit()
    return RedirectResponse("/admin/users", status_code=303)


@router.post("/users/{user_id}/grant", include_in_schema=False)
async def grant_plan(
    user_id: int, request: Request, session: DBSession, plan: str = Form(...)
) -> RedirectResponse:
    require_admin(request)
    user = await session.get(User, user_id)
    if user and plan in PLANS and plan != "free":
        from app.services.subscriptions import activate_subscription

        await activate_subscription(session, user, plan)
    return RedirectResponse("/admin/users", status_code=303)


@router.get("/payments", response_class=HTMLResponse, include_in_schema=False)
async def payments_page(request: Request, session: DBSession) -> HTMLResponse:
    require_admin(request)
    payments = (
        await session.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(200))
    ).all()
    total = sum(p.amount for p in payments if p.status == "succeeded")
    return templates.TemplateResponse(
        request, "payments.html", {"payments": payments, "total": round(total, 2)}
    )


@router.get("/logs", response_class=HTMLResponse, include_in_schema=False)
async def logs_page(request: Request, session: DBSession) -> HTMLResponse:
    require_admin(request)
    logs = (await session.scalars(select(LogEntry).order_by(LogEntry.created_at.desc()).limit(300))).all()
    return templates.TemplateResponse(request, "logs.html", {"logs": logs})


@router.get("/settings", response_class=HTMLResponse, include_in_schema=False)
async def settings_page(request: Request, session: DBSession) -> HTMLResponse:
    require_admin(request)
    prompts_setting = await session.get(AppSetting, "prompts")
    limits_setting = await session.get(AppSetting, "plan_limits")
    prompts = {**DEFAULT_PROMPTS, **(prompts_setting.value if prompts_setting else {})}
    plan_limits = {
        code: (limits_setting.value or {}).get(code, PLANS[code].daily_applications)
        if limits_setting
        else PLANS[code].daily_applications
        for code in PLAN_ORDER
    }
    return templates.TemplateResponse(
        request,
        "settings.html",
        {"prompts": prompts, "plan_limits": plan_limits, "plans": PLAN_ORDER, "saved": False},
    )


@router.post("/settings", response_class=HTMLResponse, include_in_schema=False)
async def settings_save(request: Request, session: DBSession) -> HTMLResponse:
    require_admin(request)
    form = await request.form()
    prompts = {
        key: str(form.get(f"prompt_{key}") or "").strip()
        for key in DEFAULT_PROMPTS
        if form.get(f"prompt_{key}")
    }
    plan_limits = {}
    for code in PLAN_ORDER:
        value = form.get(f"limit_{code}")
        if value:
            try:
                plan_limits[code] = max(0, int(value))
            except ValueError:
                continue

    for key, value in (("prompts", prompts), ("plan_limits", plan_limits)):
        setting = await session.get(AppSetting, key)
        if setting is None:
            session.add(AppSetting(key=key, value=value))
        else:
            setting.value = value
            setting.updated_at = datetime.now(timezone.utc)
    await session.commit()
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "prompts": {**DEFAULT_PROMPTS, **prompts},
            "plan_limits": {
                code: plan_limits.get(code, PLANS[code].daily_applications) for code in PLAN_ORDER
            },
            "plans": PLAN_ORDER,
            "saved": True,
        },
    )
