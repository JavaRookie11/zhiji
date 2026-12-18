from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.config import settings
from app.core.config_store import get_config_int
from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.models.entities import Subscription, Task
from app.modules.credits import service as credits
from app.modules.users import service as users_service

router = APIRouter(tags=["me"])


class PatchMeIn(BaseModel):
    nickname: str | None = Field(default=None, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=512)


def _current_subscription(db, user_id: int) -> dict[str, Any] | None:
    now = datetime.now()
    sub = db.execute(
        select(Subscription)
        .where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.current_period_end > now,
        )
        .order_by(Subscription.current_period_end.desc())
        .limit(1)
    ).scalar_one_or_none()
    if sub is None:
        return None
    return {
        "product_code": sub.product_code,
        "tier_key": sub.tier_key,
        "billing_cycle": sub.billing_cycle,
        "status": sub.status,
        "current_period_start": sub.current_period_start.isoformat(),
        "current_period_end": sub.current_period_end.isoformat(),
        "cancel_at_period_end": bool(sub.cancel_at_period_end),
    }


@router.get("/me")
def get_me(db: DbSession, user: CurrentUser):
    summary = credits.summary(db, user.id)
    return ok(
        {
            "user": {
                "id": user.id,
                "phone": user.phone,
                "nickname": user.nickname,
                "avatar_url": user.avatar_url,
                "created_at": user.created_at.isoformat() if user.created_at else None,
            },
            "credit_summary": {
                "available_points": summary["available_points"],
                "frozen_points": summary["frozen_points"],
            },
            "subscription": _current_subscription(db, user.id),
        }
    )


@router.patch("/me")
def patch_me(body: PatchMeIn, db: DbSession, user: CurrentUser):
    if body.nickname is not None:
        user.nickname = body.nickname.strip()
    if body.avatar_url is not None:
        user.avatar_url = body.avatar_url
    user.updated_at = datetime.now()
    db.commit()
    return ok({"id": user.id, "nickname": user.nickname, "avatar_url": user.avatar_url})


@router.post("/me/avatar/upload")
async def avatar_upload(db: DbSession, user: CurrentUser, file: UploadFile = File(...)):
    return ok(await users_service.save_avatar(db, user, file))


@router.get("/me/credits")
def my_credits(db: DbSession, user: CurrentUser):
    return ok(credits.summary(db, user.id))


@router.get("/me/limits")
def my_limits(db: DbSession, user: CurrentUser):
    max_video = get_config_int(db, "user_max_concurrent_video", settings.user_max_concurrent_video)
    max_image = get_config_int(db, "user_max_concurrent_image", settings.user_max_concurrent_image)
    running_video = db.execute(
        select(func.count())
        .select_from(Task)
        .where(Task.user_id == user.id, Task.biz_type == "video", Task.status.in_(["pending", "running"]))
    ).scalar_one()
    running_image = db.execute(
        select(func.count())
        .select_from(Task)
        .where(Task.user_id == user.id, Task.biz_type == "image", Task.status.in_(["pending", "running"]))
    ).scalar_one()
    return ok(
        {
            "max_concurrent_video": max_video,
            "max_concurrent_image": max_image,
            "running_video": int(running_video),
            "running_image": int(running_image),
        }
    )
