from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession
from app.core.errors import not_found, param_error
from app.core.response import ok
from app.models.entities import Task
from app.modules.credits import service as credits
from app.modules.registry import service as registry
from app.modules.tasks import service as tasks

router = APIRouter(tags=["credits"])

# 参考站的计价接口名（保留语义，前端不用改）
ESTIMATE_ENDPOINTS = (
    "image-points",
    "video-points",
    "video-enhance-points",
    "video-subtitle-erase-points",
    "voice-points",
    "understanding-points",
    "image-enhance-points",
)
MODEL_ID_KEYS = ("model_key", "model_id", "image_model_id", "video_model_id")


@router.get("/credits/balance")
def balance(db: DbSession, user: CurrentUser):
    s = credits.summary(db, user.id)
    return ok(
        {
            "available_points": s["available_points"],
            "frozen_points": s["frozen_points"],
            "by_source": s["by_source"],
        }
    )


@router.get("/credits/transactions")
def transactions(
    db: DbSession,
    user: CurrentUser,
    cursor: int | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    change_type: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
):
    return ok(
        credits.list_transactions(
            db,
            user.id,
            cursor=cursor,
            limit=limit,
            change_type=change_type,
            created_from=created_from,
            created_to=created_to,
        )
    )


@router.get("/credits/expiring")
def expiring(db: DbSession, user: CurrentUser):
    return ok(credits.summary(db, user.id)["expiring_soon"])


@router.get("/credits/tasks/{task_no}")
def task_credits(task_no: str, db: DbSession, user: CurrentUser):
    task = db.execute(
        select(Task).where(Task.task_no == task_no, Task.user_id == user.id)
    ).scalar_one_or_none()
    if task is None:
        raise not_found("任务不存在")
    return ok(
        {
            "task_no": task.task_no,
            "estimated_points": task.estimated_points,
            "actual_points": task.actual_points,
            "status": task.status,
        }
    )


def _estimate(db, request: Request) -> dict[str, Any]:
    params = dict(request.query_params)
    model_ref = None
    for key in MODEL_ID_KEYS:
        if params.get(key):
            model_ref = params[key]
            break
    if not model_ref:
        raise param_error("缺少模型参数（model_key / model_id）")

    if str(model_ref).isdigit():
        model = registry.get_model(db, int(model_ref))
        model_key = model.model_key
    else:
        model_key = str(model_ref)

    for key in MODEL_ID_KEYS:
        params.pop(key, None)

    model, pricing, breakdown = tasks.estimate(db, model_key, params)
    return {
        "model_key": model.model_key,
        "billing_mode": pricing.billing_mode,
        "points": breakdown.points,
        "breakdown": breakdown.to_dict(),
    }


def _make_estimate_endpoint(name: str):
    def endpoint(request: Request, db: DbSession):
        return ok(_estimate(db, request))

    endpoint.__name__ = "estimate_" + name.replace("-", "_")
    return endpoint


for _name in ESTIMATE_ENDPOINTS:
    router.add_api_route(
        "/credits/" + _name, _make_estimate_endpoint(_name), methods=["GET"]
    )
