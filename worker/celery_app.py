"""Celery 应用（Worker / Beat）。

启动（项目根目录）：
    cd worker
    celery -A celery_app worker -l info -Q q_default,q_image,q_video --pool=solo   # Windows 用 solo
    celery -A celery_app beat -l info
"""

from __future__ import annotations

import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from celery import Celery  # noqa: E402
from celery.schedules import crontab  # noqa: E402

from app.core.config import settings  # noqa: E402

celery_app = Celery(
    "aidrama",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["worker_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=False,
    task_track_started=True,
    task_routes={
        "worker.run_task": {"queue": "q_default"},
        "worker.close_expired_orders": {"queue": "q_default"},
        "worker.expire_credits": {"queue": "q_default"},
        "worker.scan_running_tasks": {"queue": "q_default"},
    },
    beat_schedule={
        "close-expired-orders": {
            "task": "worker.close_expired_orders",
            "schedule": 60.0,
        },
        "scan-running-tasks": {
            "task": "worker.scan_running_tasks",
            "schedule": 30.0,
        },
        "expire-credits": {
            "task": "worker.expire_credits",
            "schedule": crontab(hour=0, minute=5),
        },
    },
)
