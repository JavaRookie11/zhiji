"""画布并发：乐观锁保存与编辑锁抢占。"""

from __future__ import annotations

import random
import threading

from app.core.db import session_scope
from app.core.errors import PRECONDITION_FAILED, AppError
from app.models.entities import Canvas, User
from app.modules.canvas import service as canvas_service


def _user(client) -> dict:
    phone = "138" + "".join(str(random.randint(0, 9)) for _ in range(8))
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "Test123456", "display_name": "画布并发测试"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    h = {"Authorization": f"Bearer {data['access_token']}"}
    resp = client.post(
        "/api/v1/canvas-studio/projects", json={"name": "并发画布", "description": ""}, headers=h
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()["data"]
    return {
        "user_id": data["user"]["id"],
        "project_id": body["project"]["id"],
        "canvas_id": body["canvas"]["id"],
        "version": body["canvas"]["version"],
    }


def _graph(tag: str) -> dict:
    return {
        "nodes": [{"id": f"n_{tag}", "type": "text", "x": 0, "y": 0, "data": {"text": tag}}],
        "edges": [],
        "viewport": {"x": 0, "y": 0, "zoom": 1},
    }


def test_save_canvas_same_version_concurrent(client):
    ctx = _user(client)
    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, object]] = []

    def worker(tag: str) -> None:
        try:
            with session_scope() as db:
                u = db.get(User, ctx["user_id"])
                barrier.wait(timeout=10)
                canvas = canvas_service.save_canvas(
                    db,
                    u,
                    ctx["project_id"],
                    ctx["canvas_id"],
                    graph=_graph(tag),
                    version=ctx["version"],
                )
                outcomes.append((tag, canvas.version))
        except AppError as exc:
            outcomes.append(("err", exc.code))

    threads = [threading.Thread(target=worker, args=(tag,)) for tag in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(outcomes) == 2
    winners = [o for o in outcomes if o[0] != "err"]
    errors = [o for o in outcomes if o[0] == "err"]
    assert len(winners) == 1 and len(errors) == 1
    assert errors[0][1] == PRECONDITION_FAILED
    assert winners[0][1] == ctx["version"] + 1

    with session_scope() as db:
        canvas = db.get(Canvas, ctx["canvas_id"])
        assert canvas.version == ctx["version"] + 1
        assert canvas.graph["nodes"][0]["id"] == f"n_{winners[0][0]}"


def test_acquire_lock_concurrent_only_one_owner(client):
    ctx = _user(client)
    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, object]] = []

    def worker(owner: str) -> None:
        try:
            with session_scope() as db:
                u = db.get(User, ctx["user_id"])
                barrier.wait(timeout=10)
                canvas = canvas_service.acquire_lock(
                    db, u, ctx["project_id"], ctx["canvas_id"], owner
                )
                outcomes.append((owner, canvas.lock_owner))
        except AppError as exc:
            outcomes.append(("err", exc.code))

    threads = [threading.Thread(target=worker, args=(owner,)) for owner in ("tab-a", "tab-b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(outcomes) == 2
    owners = [o for o in outcomes if o[0] != "err"]
    errors = [o for o in outcomes if o[0] == "err"]
    assert len(owners) == 1 and len(errors) == 1
    assert errors[0][1] == PRECONDITION_FAILED
    with session_scope() as db:
        canvas = db.get(Canvas, ctx["canvas_id"])
        assert canvas.lock_owner == owners[0][0]
