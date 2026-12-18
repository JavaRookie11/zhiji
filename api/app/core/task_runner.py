"""任务执行器投递。

TASK_RUNNER=celery  → 投递到 Celery 队列（部署环境）
TASK_RUNNER=thread  → API 进程内起后台线程轮询（本地开发，没起 worker 也能跑通）

两条路径最终都调用 app.modules.tasks.service.run_to_completion，行为一致。
"""

from __future__ import annotations

import logging
import threading

from app.core.config import settings

logger = logging.getLogger(__name__)


def dispatch_task_poll(task_id: int) -> str:
    if settings.task_runner == "none":  # 测试用：由测试代码自己驱动轮询
        return "none"
    if settings.task_runner == "thread":
        threading.Thread(target=_run_in_thread, args=(task_id,), daemon=True).start()
        return "thread"

    from celery import Celery

    client = Celery(broker=settings.celery_broker_url)
    client.send_task("worker.run_task", args=[task_id], queue="q_default")
    return "celery"


def _run_in_thread(task_id: int) -> None:
    from app.modules.tasks import service as tasks

    try:
        tasks.run_to_completion(task_id)
    except Exception:  # noqa: BLE001
        logger.exception("task %s failed in thread runner", task_id)
