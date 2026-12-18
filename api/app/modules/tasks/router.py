from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.modules.tasks import service

router = APIRouter(tags=["tasks"])


@router.get("/tasks/{task_no}")
def get_task(task_no: str, db: DbSession, user: CurrentUser):
    return ok(service.task_to_dict(service.get_task(db, user, task_no)))


@router.post("/tasks/{task_no}/cancel")
def cancel_task(task_no: str, db: DbSession, user: CurrentUser):
    return ok(service.task_to_dict(service.cancel_task(db, user, task_no)))


@router.get("/tasks")
def list_tasks(
    db: DbSession,
    user: CurrentUser,
    biz_type: str | None = None,
    cursor: int | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    return ok(service.list_tasks(db, user, biz_type=biz_type, cursor=cursor, limit=limit))
