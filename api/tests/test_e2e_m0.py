"""M0 端到端验收：注册登录 → 充值 → 预扣积分 → 调通一个模型 → 结算 → 对账。"""

from __future__ import annotations

import random

from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import Task
from app.modules.credits import service as credits
from app.modules.tasks import service as tasks


def _new_phone() -> str:
    return "139" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _register(client) -> dict:
    phone = _new_phone()
    r = client.post(
        "/api/v1/auth/register",
        json={
            "phone": phone,
            "password": "Test123456",
            "display_name": "M0 测试",
            "doc_consents": ["user_agreement", "privacy_policy"],
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"] == 0
    return {"phone": phone, "token": body["data"]["access_token"], "user_id": body["data"]["user"]["id"]}


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _run_task(task_no: str) -> None:
    with session_scope() as db:
        task = db.execute(select(Task).where(Task.task_no == task_no)).scalar_one()
        task_id = task.id
    tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)


def test_full_m0_loop(client):
    user = _register(client)
    h = _auth(user["token"])

    # 1) 新用户余额为 0
    me = client.get("/api/v1/me", headers=h).json()["data"]
    assert me["credit_summary"]["available_points"] == 0
    assert me["subscription"] is None

    # 2) 下单前先看套餐
    packs = client.get("/api/v1/packages/credit-packs").json()["data"]
    assert any(p["product_code"] == "pack_100" for p in packs)

    # 3) 下单（积分包 100 元 = 2000 积分）
    order = client.post("/api/v1/orders/subscribe", json={"product_code": "pack_100"}, headers=h)
    assert order.status_code == 200, order.text
    order_data = order.json()["data"]
    assert order_data["amount_fen"] == 10000
    assert order_data["status"] == "pending"

    # 4) 待支付订单拦截
    again = client.post("/api/v1/orders/subscribe", json={"product_code": "pack_50"}, headers=h)
    assert again.status_code == 409
    assert again.json()["code"] == 43004

    # 5) 微信 Native 下单拿二维码
    qr = client.post(f"/api/v1/orders/{order_data['id']}/wechat/qrcode", headers=h)
    assert qr.status_code == 200, qr.text
    assert qr.json()["data"]["trade_type"] == "NATIVE"
    assert qr.json()["data"]["qrcode_url"]

    # 6) 回调验签失败要拒绝
    bad = client.post(
        "/api/v1/pay/notify/wechat",
        json={"out_trade_no": order_data["order_no"], "transaction_id": "BAD1", "amount_fen": 10000, "mock_sign": "wrong"},
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == 43002

    # 7) 模拟扫码支付成功 → 发积分
    paid = client.post(f"/api/v1/pay/mock/{order_data['order_no']}/paid")
    assert paid.status_code == 200, paid.text
    assert paid.json()["data"]["paid"] is True

    balance = client.get("/api/v1/credits/balance", headers=h).json()["data"]
    assert balance["available_points"] == 2000
    assert balance["by_source"]["purchase"] == 2000

    # 8) 重复回调只发一次积分（幂等）
    dup = client.post(f"/api/v1/pay/mock/{order_data['order_no']}/paid")
    assert dup.json()["data"].get("duplicate") is True
    assert client.get("/api/v1/credits/balance", headers=h).json()["data"]["available_points"] == 2000

    # 9) 预估积分
    est = client.get(
        "/api/v1/credits/image-points",
        params={"model_key": "gpt-image-2", "max_images": 1, "quality": "medium", "size": "1024x1024"},
    )
    assert est.status_code == 200, est.text
    estimated = est.json()["data"]["points"]
    assert estimated > 0

    # 10) 提交生图任务 → 预扣积分
    gen = client.post(
        "/api/v1/image-studio/generate",
        json={"model_key": "gpt-image-2", "prompt": "一只在雪夜里奔跑的柴犬", "size": "1024x1024", "quality": "medium", "max_images": 1},
        headers={**h, "Idempotency-Key": "m0-e2e-1"},
    )
    assert gen.status_code == 200, gen.text
    task_no = gen.json()["data"]["task_no"]
    assert gen.json()["data"]["estimated_points"] == estimated

    after_freeze = client.get("/api/v1/credits/balance", headers=h).json()["data"]
    assert after_freeze["available_points"] == 2000 - estimated
    assert after_freeze["frozen_points"] == estimated

    # 11) 幂等：同一 Idempotency-Key 返回同一任务
    gen2 = client.post(
        "/api/v1/image-studio/generate",
        json={"model_key": "gpt-image-2", "prompt": "一只在雪夜里奔跑的柴犬", "size": "1024x1024", "quality": "medium", "max_images": 1},
        headers={**h, "Idempotency-Key": "m0-e2e-1"},
    )
    assert gen2.json()["data"]["task_no"] == task_no
    assert gen2.json()["data"]["created"] is False

    # 12) Worker 轮询到成功 → 结算
    _run_task(task_no)
    task = client.get(f"/api/v1/tasks/{task_no}", headers=h).json()["data"]
    assert task["status"] == "succeeded", task
    assert task["actual_points"] == estimated
    assert task["result"]["assets"]

    final = client.get("/api/v1/credits/balance", headers=h).json()["data"]
    assert final["available_points"] == 2000 - estimated
    assert final["frozen_points"] == 0

    # 13) 失败任务全额退回
    fail = client.post(
        "/api/v1/image-studio/generate",
        json={"model_key": "gpt-image-2", "prompt": "模拟失败", "size": "1024x1024", "quality": "medium", "max_images": 1, "mock_fail": True},
        headers=h,
    )
    fail_no = fail.json()["data"]["task_no"]
    _run_task(fail_no)
    failed = client.get(f"/api/v1/tasks/{fail_no}", headers=h).json()["data"]
    assert failed["status"] == "failed"
    assert client.get("/api/v1/credits/balance", headers=h).json()["data"]["available_points"] == 2000 - estimated

    # 14) 流水与对账不变式
    tx = client.get("/api/v1/credits/transactions", headers=h).json()["data"]["items"]
    types = [t["change_type"] for t in tx]
    assert "grant" in types and "freeze" in types and "consume" in types and "refund" in types

    with session_scope() as db:
        inv = credits.check_invariants(db, user["user_id"])
    assert inv["ok"] is True, inv


def test_insufficient_credits(client):
    user = _register(client)
    h = _auth(user["token"])
    r = client.post(
        "/api/v1/image-studio/generate",
        json={"model_key": "gpt-image-2", "prompt": "没钱也要生成", "size": "1024x1024", "quality": "medium", "max_images": 1},
        headers=h,
    )
    assert r.status_code == 402
    assert r.json()["code"] == 42001


def test_subscription_order_and_blocking(client):
    user = _register(client)
    h = _auth(user["token"])

    order = client.post("/api/v1/orders/subscribe", json={"product_code": "creator_standard_yearly"}, headers=h)
    assert order.status_code == 200, order.text
    order_no = order.json()["data"]["order_no"]

    client.post(f"/api/v1/pay/mock/{order_no}/paid")
    sub = client.get("/api/v1/packages/subscription", headers=h).json()["data"]
    assert sub["product_code"] == "creator_standard_yearly"
    assert sub["billing_cycle"] == "yearly"

    balance = client.get("/api/v1/credits/balance", headers=h).json()["data"]
    assert balance["by_source"]["subscribe"] == 2000

    # 已有生效订阅时不能再买订阅
    blocked = client.post("/api/v1/orders/subscribe", json={"product_code": "creator_plus_yearly"}, headers=h)
    assert blocked.status_code == 409
    assert blocked.json()["code"] == 46002


def test_custom_points_order(client):
    user = _register(client)
    h = _auth(user["token"])
    r = client.post("/api/v1/orders/subscribe", json={"points": 500}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["amount_fen"] == 2500  # 500 积分 ÷ 0.2 = 2500 分
