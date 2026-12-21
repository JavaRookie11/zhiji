"""任务生命周期与并发边界：超时退款、幂等并发。"""

from __future__ import annotations

import random
import threading

from sqlalchemy import func, select

from app.core.db import session_scope
from app.models.entities import Task, User
from app.modules.credits import service as credits
from app.modules.gateway.base import ProviderResult
from app.modules.tasks import service as tasks

IMG_PARAMS = {"prompt": "生命周期测试", "size": "1024x1024", "quality": "medium", "max_images": 1}


def _phone() -> str:
    return "136" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _registered(client, *, points: int = 3000) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": _phone(), "password": "Test123456", "display_name": "生命周期测试"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    h = {"Authorization": f"Bearer {data['access_token']}"}
    if points:
        order = client.post(
            "/api/v1/orders/credit-pack", json={"points": points}, headers=h
        ).json()["data"]
        client.post(f"/api/v1/pay/mock/{order['order_no']}/paid")
    return {"user_id": data["user"]["id"], "headers": h}


def _balance(client, user: dict) -> dict:
    return client.get("/api/v1/credits/balance", headers=user["headers"]).json()["data"]


def test_timeout_refunds_and_notifies_project(client, monkeypatch):
    user = _registered(client)

    called: list[int] = []
    from app.modules.drama import service as drama_service

    monkeypatch.setattr(
        drama_service, "on_task_failed", lambda db, task: called.append(task.id)
    )
    monkeypatch.setattr(tasks.gateway, "poll", lambda *a, **k: ProviderResult(status="running"))
    monkeypatch.setattr(tasks.gateway, "cancel", lambda *a, **k: True)

    with session_scope() as db:
        u = db.get(User, user["user_id"])
        task, created = tasks.create_task(
            db,
            user=u,
            biz_type="image",
            model_key="gpt-image-2",
            params=dict(IMG_PARAMS),
            idempotency_key=f"timeout-{user['user_id']}",
            project_type="drama",
            project_id=1,
        )
        task_id, task_no = task.id, task.task_no
    assert created is True

    result = tasks.run_to_completion(task_id, interval=0.05, max_seconds=0.2)
    assert result == {"task_no": task_no, "status": "timeout"}
    assert called == [task_id]

    with session_scope() as db:
        t = db.get(Task, task_id)
        assert t.status == "timeout"
        assert t.error_code == "TASK_TIMEOUT"
        assert t.finished_at is not None and t.updated_at is not None
        inv = credits.check_invariants(db, user["user_id"])
    assert inv["ok"] is True, inv

    balance = _balance(client, user)
    assert balance["frozen_points"] == 0
    assert balance["available_points"] == 3000


def test_create_task_same_idempotency_key_concurrent(client, monkeypatch):
    user = _registered(client)
    uid = user["user_id"]
    barrier = threading.Barrier(2)
    original = tasks.estimate

    def slow_estimate(*args, **kwargs):
        out = original(*args, **kwargs)
        barrier.wait(timeout=10)
        return out

    monkeypatch.setattr(tasks, "estimate", slow_estimate)

    results: list[tuple[int, bool]] = []
    errors: list[Exception] = []

    def worker() -> None:
        try:
            with session_scope() as db:
                u = db.get(User, uid)
                task, created = tasks.create_task(
                    db,
                    user=u,
                    biz_type="image",
                    model_key="gpt-image-2",
                    params=dict(IMG_PARAMS),
                    idempotency_key=f"race-{uid}",
                )
                results.append((task.id, created))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert errors == []
    assert len(results) == 2
    assert len({row[0] for row in results}) == 1
    assert sorted(row[1] for row in results) == [False, True]
    with session_scope() as db:
        count = db.execute(
            select(func.count())
            .select_from(Task)
            .where(Task.user_id == uid, Task.idempotency_key == f"race-{uid}")
        ).scalar_one()
    assert count == 1
