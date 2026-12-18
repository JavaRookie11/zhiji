"""后台鉴权：独立 admin_users + admin_sessions，不与普通用户共用 token。"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import FORBIDDEN, UNAUTHORIZED, AppError
from app.core.security import hash_token, verify_password
from app.models.entities import AdminSession, AdminUser, AuditLog

ADMIN_SESSION_HOURS = 12
DbSession = Annotated[Session, Depends(get_db)]


def login(db: Session, *, username: str, password: str, ip: str | None, ua: str | None) -> dict:
    admin = db.execute(
        select(AdminUser).where(AdminUser.username == username)
    ).scalar_one_or_none()
    if admin is None or admin.status != 1 or not verify_password(password, admin.password_hash):
        raise AppError(UNAUTHORIZED, "账号或密码不正确", http_status=401)

    raw = secrets.token_urlsafe(32)
    now = datetime.now()
    db.add(
        AdminSession(
            admin_id=admin.id,
            token_hash=hash_token(raw),
            ip=ip,
            expires_at=now + timedelta(hours=ADMIN_SESSION_HOURS),
            created_at=now,
        )
    )
    admin.last_login_at = now
    admin.last_login_ip = ip
    write_audit(db, admin_id=admin.id, action="admin_login", ip=ip, ua=ua)
    db.commit()
    return {
        "token": raw,
        "expires_in": ADMIN_SESSION_HOURS * 3600,
        "admin": {
            "id": admin.id,
            "username": admin.username,
            "display_name": admin.display_name,
            "role": admin.role,
        },
    }


def logout(db: Session, raw_token: str) -> None:
    session = db.execute(
        select(AdminSession).where(AdminSession.token_hash == hash_token(raw_token))
    ).scalar_one_or_none()
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now()
        db.commit()


def get_current_admin(
    db: DbSession, authorization: Annotated[str | None, Header()] = None
) -> AdminUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError(UNAUTHORIZED, "未登录后台", http_status=401)
    raw = authorization.split(" ", 1)[1].strip()
    now = datetime.now()
    session = db.execute(
        select(AdminSession).where(
            AdminSession.token_hash == hash_token(raw),
            AdminSession.revoked_at.is_(None),
            AdminSession.expires_at > now,
        )
    ).scalar_one_or_none()
    if session is None:
        raise AppError(UNAUTHORIZED, "后台会话已失效，请重新登录", http_status=401)
    admin = db.get(AdminUser, session.admin_id)
    if admin is None or admin.status != 1:
        raise AppError(UNAUTHORIZED, "后台账号不可用", http_status=401)
    return admin


CurrentAdmin = Annotated[AdminUser, Depends(get_current_admin)]


def require_roles(admin: AdminUser, allowed: set[str]) -> None:
    if admin.role not in allowed:
        raise AppError(FORBIDDEN, f"需要角色：{' / '.join(sorted(allowed))}", http_status=403)


def write_audit(
    db: Session,
    *,
    admin_id: int | None,
    action: str,
    target_type: str | None = None,
    target_id: int | None = None,
    ip: str | None = None,
    ua: str | None = None,
    detail: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_type="admin",
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=ip,
            ua=(ua or "")[:255] or None,
            detail=detail,
            created_at=datetime.now(),
        )
    )
