"""M3 我的画布：项目 / 画布图 / 版本 / 编辑锁 / 画布内生成。"""

from __future__ import annotations

import random

from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import Task
from app.modules.tasks import service as tasks


def _phone() -> str:
    return "135" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _user(client, *, credits: int = 0) -> dict:
    phone = _phone()
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "Test123456", "display_name": "画布测试"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    h = {"Authorization": f"Bearer {data['access_token']}"}
    if credits:
        order = client.post("/api/v1/orders/credit-pack", json={"points": credits}, headers=h).json()["data"]
        client.post(f"/api/v1/pay/mock/{order['order_no']}/paid")
    return {"headers": h, "phone": phone}


def _project(client, h: dict, name: str = "画布测试项目") -> tuple[dict, dict]:
    r = client.post("/api/v1/canvas-studio/projects", json={"name": name, "description": "E2E"}, headers=h)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return data["project"], data["canvas"]


def _graph() -> dict:
    return {
        "nodes": [
            {"id": "n_text", "type": "text", "x": 80, "y": 120, "data": {"text": "雪夜里的柴犬"}},
            {
                "id": "n_img",
                "type": "image_gen",
                "x": 420,
                "y": 120,
                "data": {"prompt": "雪夜里的柴犬", "result_url": "/static/mock/image-1.png"},
            },
        ],
        "edges": [
            {
                "id": "e1",
                "source": "n_text",
                "target": "n_img",
                "sourceHandle": "out",
                "targetHandle": "text",
            }
        ],
        "viewport": {"x": 0, "y": 0, "zoom": 1},
    }


def test_node_types_and_project_canvas_crud(client):
    u = _user(client)
    h = u["headers"]

    types = client.get("/api/v1/canvas-studio/node-types").json()["data"]
    keys = {t["type_key"] for t in types}
    assert {"text", "image_gen", "video_gen", "image_process", "output"} <= keys
    assert all(t["handles"] for t in types), "节点类型必须下发端口定义"

    project, canvas = _project(client, h, "短剧分镜画布")
    assert project["canvas_count"] == 1
    assert project["last_canvas_id"] == canvas["id"]
    assert canvas["version"] == 1 and canvas["node_count"] == 0
    assert canvas["graph"] == {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "zoom": 1}}

    listed = client.get("/api/v1/canvas-studio/projects", params={"keyword": "分镜"}, headers=h).json()["data"]
    assert listed["total"] == 1 and listed["items"][0]["id"] == project["id"]

    patched = client.patch(
        f"/api/v1/canvas-studio/projects/{project['id']}",
        json={"name": "改名后的画布", "description": "新描述"},
        headers=h,
    ).json()["data"]
    assert patched["name"] == "改名后的画布" and patched["description"] == "新描述"

    # 保存整图（带乐观锁 + 手动快照）
    saved = client.put(
        f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}",
        json={"graph": _graph(), "version": 1, "snapshot": True},
        headers=h,
    )
    assert saved.status_code == 200, saved.text
    saved_data = saved.json()["data"]
    assert saved_data["version"] == 2
    assert saved_data["node_count"] == 2 and saved_data["edge_count"] == 1
    assert saved_data["cover_url"] == "/static/mock/image-1.png"

    # 旧版本再保存 → 409（返回服务端当前版本）
    stale = client.put(
        f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}",
        json={"graph": _graph(), "version": 1},
        headers=h,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == 46002
    assert stale.json()["data"]["version"] == 2

    versions = client.get(
        f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}/versions", headers=h
    ).json()["data"]
    assert len(versions) == 1 and versions[0]["version"] == 2

    restored = client.post(
        f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}/versions/{versions[0]['id']}/restore",
        headers=h,
    ).json()["data"]
    assert restored["version"] == 3 and restored["node_count"] == 2

    second = client.post(
        f"/api/v1/canvas-studio/projects/{project['id']}/canvases", json={"name": "画布 2"}, headers=h
    ).json()["data"]
    assert second["id"] != canvas["id"]
    canvases = client.get(
        f"/api/v1/canvas-studio/projects/{project['id']}/canvases", headers=h
    ).json()["data"]
    assert len(canvases) == 2

    # 删除项目 = 软删，级联软删画布
    assert client.delete(f"/api/v1/canvas-studio/projects/{project['id']}", headers=h).status_code == 200
    assert client.get("/api/v1/canvas-studio/projects", headers=h).json()["data"]["items"] == []
    assert (
        client.get(
            f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}", headers=h
        ).status_code
        == 404
    )


def test_canvas_graph_validation(client):
    u = _user(client)
    h = u["headers"]
    project, canvas = _project(client, h)
    url = f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}"

    self_loop = {
        "nodes": [{"id": "a", "type": "text"}],
        "edges": [{"id": "e", "source": "a", "target": "a"}],
    }
    r = client.put(url, json={"graph": self_loop, "version": 1}, headers=h)
    assert r.status_code == 400 and "自环" in r.json()["message"]

    dangling = {
        "nodes": [{"id": "a", "type": "text"}],
        "edges": [{"id": "e", "source": "a", "target": "missing"}],
    }
    r = client.put(url, json={"graph": dangling, "version": 1}, headers=h)
    assert r.status_code == 400

    # 失败保存不推进版本
    canvas_now = client.get(url, headers=h).json()["data"]
    assert canvas_now["version"] == 1


def test_canvas_edit_lock(client):
    u = _user(client)
    h = u["headers"]
    project, canvas = _project(client, h)
    base = f"/api/v1/canvas-studio/projects/{project['id']}/canvases/{canvas['id']}/lock"

    assert client.post(base, json={"owner": "tab-A"}, headers=h).json()["data"]["locked"] is True

    blocked = client.post(base, json={"owner": "tab-B"}, headers=h)
    assert blocked.status_code == 409
    assert blocked.json()["code"] == 46002

    # 同一个 owner 再次 POST = 心跳续期
    assert client.post(base, json={"owner": "tab-A"}, headers=h).status_code == 200

    assert client.delete(base, params={"owner": "tab-B"}, headers=h).status_code == 409
    released = client.delete(base, params={"owner": "tab-A"}, headers=h).json()["data"]
    assert released["locked"] is False
    assert client.post(base, json={"owner": "tab-B"}, headers=h).status_code == 200


def test_canvas_generate_and_history(client):
    u = _user(client, credits=2000)
    h = u["headers"]
    project, canvas = _project(client, h)

    gen = client.post(
        "/api/v1/canvas-studio/generate/image",
        json={
            "canvas_id": canvas["id"],
            "node_id": "n_img",
            "kind": "image",
            "model_key": "gpt-image-2",
            "prompt": "雪夜里的柴犬，电影感",
            "params": {"size": "1024x1024", "quality": "medium", "max_images": 1},
        },
        headers=h,
    )
    assert gen.status_code == 200, gen.text
    data = gen.json()["data"]
    assert data["node_id"] == "n_img" and data["estimated_points"] > 0

    with session_scope() as db:
        task = db.execute(select(Task).where(Task.task_no == data["task_no"])).scalar_one()
        assert task.project_type == "canvas" and task.project_id == canvas["id"]
        assert task.params["node_id"] == "n_img" and task.params["canvas_id"] == canvas["id"]
        task_id = task.id
    tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)

    history = client.get(
        "/api/v1/canvas-studio/history", params={"canvas_id": canvas["id"]}, headers=h
    ).json()["data"]
    assert len(history["items"]) == 1
    item = history["items"][0]
    assert item["status"] == "succeeded" and item["node_id"] == "n_img"
    assert item["result"]["assets"][0]["url"]

    assets = client.get(
        "/api/v1/canvas-studio/assets", params={"asset_type": "image"}, headers=h
    ).json()["data"]
    assert assets["items"] and assets["items"][0]["asset_type"] == "image"

    # 未知的生成类型 → 400（voice/music/text 已在工具集里支持）
    bad = client.post(
        "/api/v1/canvas-studio/generate/unknown",
        json={"canvas_id": canvas["id"], "node_id": "n1", "model_key": "x", "prompt": "hi"},
        headers=h,
    )
    assert bad.status_code == 400
