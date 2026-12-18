"""M1：生成记录 / 删除 / 下载 / 上传 / Seedance 合规 / 运营后台（模型与计价）。"""

from __future__ import annotations

import random
from pathlib import Path

from sqlalchemy import select

from app.core.db import session_scope
from app.core.security import hash_password
from app.models.entities import AdminUser, AuditLog, ModelPricing, Task
from app.modules.tasks import service as tasks

STATIC_MOCK = Path(__file__).resolve().parents[1] / "app" / "static" / "mock" / "image-1.png"


def _new_phone() -> str:
    return "136" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _register(client) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": _new_phone(), "password": "Test123456", "display_name": "M1 测试"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return {"token": data["access_token"], "user_id": data["user"]["id"]}


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _pay(client, h, product_code="pack_100") -> None:
    order = client.post("/api/v1/orders/subscribe", json={"product_code": product_code}, headers=h)
    assert order.status_code == 200, order.text
    client.post(f"/api/v1/pay/mock/{order.json()['data']['order_no']}/paid")


def _generate(client, h, prompt="M1 记录测试", **extra) -> str:
    body = {
        "model_key": "gpt-image-2",
        "prompt": prompt,
        "size": "1024x1024",
        "quality": "medium",
        "max_images": 1,
        **extra,
    }
    r = client.post("/api/v1/image-studio/generate", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["data"]["task_no"]


def _run(task_no: str) -> None:
    with session_scope() as db:
        task = db.execute(select(Task).where(Task.task_no == task_no)).scalar_one()
        task_id = task.id
    tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)


def test_records_download_and_delete(client):
    user = _register(client)
    h = _auth(user["token"])
    _pay(client, h)
    task_no = _generate(client, h, prompt="雪夜里的柴犬")
    _run(task_no)

    records = client.get("/api/v1/image-studio/records", headers=h).json()["data"]
    assert len(records["items"]) == 1
    item = records["items"][0]
    assert item["task_no"] == task_no
    assert item["status"] == "succeeded"
    assert item["model_key"] == "gpt-image-2"
    assert item["prompt"] == "雪夜里的柴犬"
    asset = item["assets"][0]

    # 按提示词搜索
    hit = client.get("/api/v1/image-studio/records", params={"q": "柴犬"}, headers=h).json()["data"]
    assert len(hit["items"]) == 1
    miss = client.get("/api/v1/image-studio/records", params={"q": "不存在的词"}, headers=h).json()["data"]
    assert miss["items"] == []

    # 下载
    dl = client.get(f"/api/v1/images/{asset['id']}/download", headers=h)
    assert dl.status_code == 200, dl.text
    assert dl.json()["data"]["url"] == asset["url"]
    assert client.get(asset["url"]).status_code == 200

    # 删除记录后列表为空、素材不可下载
    assert client.delete(f"/api/v1/image-studio/records/{task_no}", headers=h).status_code == 200
    after = client.get("/api/v1/image-studio/records", headers=h).json()["data"]
    assert after["items"] == []
    assert client.get(f"/api/v1/images/{asset['id']}/download", headers=h).status_code == 404


def test_upload_and_format_rejection(client):
    user = _register(client)
    h = _auth(user["token"])

    data = STATIC_MOCK.read_bytes()
    r = client.post(
        "/api/v1/image-studio/upload/image",
        headers=h,
        files={"file": ("ref.png", data, "image/png")},
    )
    assert r.status_code == 200, r.text
    payload = r.json()["data"]
    assert payload["url"].startswith("/static/uploads/")
    assert payload["size_bytes"] == len(data)
    assert client.get(payload["url"]).status_code == 200

    bad = client.post(
        "/api/v1/image-studio/upload/image",
        headers=h,
        files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == 40001


def test_seedance_compliance():
    from app.modules.studio import service as studio

    ok_item = {"url": "a.png", "format": "png", "width": 1920, "height": 1080, "size_bytes": 2_000_000}
    bad_item = {"url": "b.png", "format": "png", "width": 8000, "height": 200, "size_bytes": 40_000_000}
    result = studio.check_seedance_compliance([ok_item, bad_item])
    assert result["items"][0]["passed"] is True
    assert result["items"][1]["passed"] is False
    assert len(result["items"][1]["reasons"]) >= 3
    assert result["all_passed"] is False


def _admin_token(client) -> str:
    # 测试库与开发库混用：临时口令登录后立刻把原 hash 还原，避免把本地 admin 口令改掉
    with session_scope() as db:
        admin = db.execute(select(AdminUser).where(AdminUser.username == "admin")).scalar_one()
        previous_hash = admin.password_hash
        admin.password_hash = hash_password("AdminTest@2026")
    try:
        r = client.post(
            "/api/v1/admin/auth/login", json={"username": "admin", "password": "AdminTest@2026"}
        )
        assert r.status_code == 200, r.text
        return r.json()["data"]["token"]
    finally:
        with session_scope() as db:
            admin = db.execute(select(AdminUser).where(AdminUser.username == "admin")).scalar_one()
            admin.password_hash = previous_hash


def test_admin_models_and_pricing(client):
    # 普通用户 token 不能进后台
    user = _register(client)
    assert client.get("/api/v1/admin/models", headers=_auth(user["token"])).status_code == 401

    token = _admin_token(client)
    ah = {"Authorization": f"Bearer {token}"}

    models = client.get("/api/v1/admin/models", headers=ah).json()["data"]
    assert len(models) >= 16
    target = next(m for m in models if m["model_key"] == "gpt-image-2")
    assert target["channels"], "模型应至少有一个通道"
    pricing = target["pricing"][0]

    before = client.get(
        "/api/v1/credits/image-points",
        params={"model_key": "gpt-image-2", "max_images": 1, "quality": "medium", "size": "1024x1024"},
    ).json()["data"]["points"]

    # 改价：基础单价 40 → 50
    r = client.patch(
        f"/api/v1/admin/model-pricing/{pricing['id']}",
        headers=ah,
        json={"unit_points": 50, "reason": "M1 测试调价"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["unit_points"] == 50

    after = client.get(
        "/api/v1/credits/image-points",
        params={"model_key": "gpt-image-2", "max_images": 1, "quality": "medium", "size": "1024x1024"},
    ).json()["data"]["points"]
    assert after == before + 10

    # 留痕
    history = client.get(f"/api/v1/admin/model-pricing/{pricing['id']}/history", headers=ah).json()["data"]
    assert history and history[0]["after"]["unit_points"] == 50
    assert history[0]["before"]["unit_points"] == 40
    assert history[0]["reason"] == "M1 测试调价"

    with session_scope() as db:
        actions = [
            a.action
            for a in db.execute(select(AuditLog).where(AuditLog.actor_type == "admin")).scalars()
        ]
    assert "pricing_update" in actions

    # 改回原值，避免影响其他测试
    client.patch(
        f"/api/v1/admin/model-pricing/{pricing['id']}",
        headers=ah,
        json={"unit_points": 40, "reason": "M1 测试还原"},
    )
    with session_scope() as db:
        p = db.get(ModelPricing, pricing["id"])
        assert p is not None and p.unit_points == 40


def test_admin_model_offline(client):
    token = _admin_token(client)
    ah = {"Authorization": f"Bearer {token}"}

    model_key = f"m1-test-model-{random.randint(1000, 9999)}"
    created = client.post(
        "/api/v1/admin/models",
        headers=ah,
        json={
            "model_key": model_key,
            "provider_id": 1,
            "capability": "text_to_image",
            "display_name": "M1 测试模型",
            "capabilities": {"size_options": ["1024x1024"]},
        },
    )
    assert created.status_code == 200, created.text
    model_id = created.json()["data"]["id"]

    off = client.delete(f"/api/v1/admin/models/{model_id}", headers=ah)
    assert off.status_code == 200
    assert off.json()["data"]["status"] == 0

    # 下线后前台不可见
    visible = client.get("/api/v1/models", params={"capability": "text_to_image"}).json()["data"]
    assert all(m["model_key"] != model_key for m in visible)
