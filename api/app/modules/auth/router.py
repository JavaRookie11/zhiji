from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.models.entities import SiteDocument
from app.modules.auth import service
from app.modules.auth.schemas import (
    LoginIn,
    LogoutIn,
    PhoneChangeIn,
    PasswordResetIn,
    RefreshIn,
    RegisterIn,
    SmsLoginIn,
    SmsSendIn,
)

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


@router.get("/auth/capabilities")
def auth_capabilities(db: DbSession):
    return ok(service.capabilities(db))


@router.post("/auth/register")
def register(body: RegisterIn, request: Request, db: DbSession):
    user = service.register(
        db,
        phone=body.phone,
        password=body.password,
        display_name=body.display_name,
        doc_consents=body.doc_consents,
        ip=_client_ip(request),
        ua=request.headers.get("user-agent"),
    )
    tokens = service.issue_tokens(db, user, device=request.headers.get("user-agent"), ip=_client_ip(request))
    return ok({**tokens, "user": {"id": user.id, "phone": user.phone, "nickname": user.nickname}})


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: DbSession):
    user = service.login_with_password(db, phone=body.phone, password=body.password, ip=_client_ip(request))
    tokens = service.issue_tokens(db, user, device=request.headers.get("user-agent"), ip=_client_ip(request))
    return ok({**tokens, "user": {"id": user.id, "phone": user.phone, "nickname": user.nickname}})


@router.post("/auth/sms/send")
def sms_send(body: SmsSendIn, request: Request, db: DbSession):
    return ok(service.send_sms_code(db, body.phone, body.scene, ip=_client_ip(request)))


@router.post("/auth/sms/login")
def sms_login(body: SmsLoginIn, request: Request, db: DbSession):
    user = service.login_with_sms(
        db,
        phone=body.phone,
        code=body.code,
        doc_consents=body.doc_consents,
        ip=_client_ip(request),
        ua=request.headers.get("user-agent"),
    )
    tokens = service.issue_tokens(db, user, device=request.headers.get("user-agent"), ip=_client_ip(request))
    return ok({**tokens, "user": {"id": user.id, "phone": user.phone, "nickname": user.nickname}})


@router.post("/auth/refresh")
def refresh(body: RefreshIn, request: Request, db: DbSession):
    return ok(service.refresh_tokens(db, body.refresh_token, ip=_client_ip(request)))


@router.post("/auth/logout")
def logout(body: LogoutIn, db: DbSession):
    service.revoke_refresh_token(db, body.refresh_token)
    return ok()


@router.post("/auth/phone/change")
def phone_change(body: PhoneChangeIn, db: DbSession, user: CurrentUser):
    changed = service.change_phone(
        db,
        user=user,
        old_phone=body.old_phone,
        new_phone=body.new_phone,
        code=body.code,
    )
    return ok({"id": changed.id, "phone": changed.phone})


@router.post("/auth/password/reset")
def password_reset(body: PasswordResetIn, db: DbSession):
    service.reset_password(db, phone=body.phone, code=body.code, new_password=body.new_password)
    return ok()


@router.get("/site-documents/current")
def current_documents(db: DbSession):
    rows = list(
        db.execute(select(SiteDocument).where(SiteDocument.is_current == 1).order_by(SiteDocument.id)).scalars()
    )
    return ok(
        [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "version": d.version,
                "title": d.title,
                "content_url": d.content_url,
            }
            for d in rows
        ]
    )


@router.post("/site-documents/consent")
def consent(
    db: DbSession,
    user: CurrentUser,
    request: Request,
    doc_types: list[str],
    user_agent: Annotated[str | None, Header()] = None,
):
    service.record_consents(db, user.id, doc_types, _client_ip(request), user_agent)
    db.commit()
    return ok()
