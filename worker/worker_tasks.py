"""Celery 任务定义。"""

from __future__ import annotations

from datetime import datetime, timedelta

from celery_app import celery_app
from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import Task
from app.modules.billing import service as billing
from app.modules.credits import service as credits
from app.modules.tasks import service as tasks


@celery_app.task(name="worker.run_task")
def run_task(task_id: int) -> dict:
    """轮询供应商直到终态，结算或退回积分。"""
    return tasks.run_to_completion(task_id)


@celery_app.task(name="worker.close_expired_orders")
def close_expired_orders() -> dict:
    with session_scope() as db:
        n = billing.close_expired_orders(db)
    return {"closed": n}


@celery_app.task(name="worker.expire_credits")
def expire_credits() -> dict:
    with session_scope() as db:
        n = credits.expire_due(db)
    return {"expired_grants": n}


@celery_app.task(name="worker.scan_running_tasks")
def scan_running_tasks() -> dict:
    """兜底：超过 60 秒没被轮询过的 running 任务重新投递（Worker 重启后断点续跑）。"""
    stale_before = datetime.now() - timedelta(seconds=60)
    with session_scope() as db:
        rows = list(
            db.execute(
                select(Task.id).where(
                    Task.status == "running", Task.updated_at < stale_before
                )
            ).scalars()
        )
    for task_id in rows:
        run_task.delay(task_id)
    return {"rescanned": len(rows)}
