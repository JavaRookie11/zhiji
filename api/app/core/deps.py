"""FastAPI 依赖：数据库会话、当前登录用户。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import unauthorized
from app.core.security import decode_access_token
from app.models.entities import User

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise unauthorized()
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    user = db.get(User, int(payload["sub"]))
    if user is None or user.status != 1 or user.deleted_at is not None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
