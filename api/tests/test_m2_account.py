"""M2 回归：套餐 / 订单 / 订阅 / 积分接口，换绑手机号、头像上传。"""

from __future__ import annotations

import random
from pathlib import Path

from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import User, UserAuthIdentity

STATIC_MOCK = Path(__file__).resolve().parents[1] / "app" / "static" / "mock" / "image-1.png"


def _phone() -> str:
    return "137" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _register(client, phone: str | None = None) -> tuple[dict, str]:
    phone = phone or _phone()
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "Test123456", "display_name": "账号测试"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return {"Authorization": f"Bearer {data['access_token']}"}, phone


def _sms_code(client, phone: str, scene: str) -> str:
    r = client.post("/api/v1/auth/sms/send", json={"phone": phone, "scene": scene})
    assert r.status_code == 200, r.text
    return r.json()["data"]["dev_code"]


def test_change_phone_ok(client):
    h, old_phone = _register(client)
    new_phone = _phone()
    code = _sms_code(client, new_phone, "bind")

    r = client.post(
        "/api/v1/auth/phone/change",
        json={"old_phone": old_phone, "new_phone": new_phone, "code": code},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["phone"] == new_phone

    with session_scope() as db:
        user = db.execute(select(User).where(User.phone == new_phone)).scalar_one()
        identity = db.execute(
            select(UserAuthIdentity).where(
                UserAuthIdentity.user_id == user.id,
                UserAuthIdentity.identity_type == "phone",
            )
        ).scalar_one()
        assert identity.identity_value == new_phone

    # 旧号不能再登录，新号可以
    assert client.post(
        "/api/v1/auth/login", json={"phone": old_phone, "password": "Test123456"}
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login", json={"phone": new_phone, "password": "Test123456"}
    ).status_code == 200


def test_change_phone_rejects_bad_input(client):
    h, old_phone = _register(client)
    _h2, taken_phone = _register(client)
    new_phone = _phone()
    code = _sms_code(client, new_phone, "bind")

    # 旧号与账号不一致
    r = client.post(
        "/api/v1/auth/phone/change",
        json={"old_phone": _phone(), "new_phone": _phone(), "code": code},
        headers=h,
    )
    assert r.status_code == 400, r.text

    # 新号已被注册
    r = client.post(
        "/api/v1/auth/phone/change",
        json={"old_phone": old_phone, "new_phone": taken_phone, "code": code},
        headers=h,
    )
    assert r.status_code == 400, r.text

    # 验证码错误
    r = client.post(
        "/api/v1/auth/phone/change",
        json={"old_phone": old_phone, "new_phone": new_phone, "code": "000000"},
        headers=h,
    )
    assert r.status_code == 400, r.text


def test_avatar_upload(client):
    h, _ = _register(client)
    data = STATIC_MOCK.read_bytes()

    r = client.post(
        "/api/v1/me/avatar/upload",
        headers=h,
        files={"file": ("avatar.png", data, "image/png")},
    )
    assert r.status_code == 200, r.text
    info = r.json()["data"]
    assert info["avatar_url"].startswith("/static/uploads/avatar/")
    assert info["width"] and info["height"]

    me = client.get("/api/v1/me", headers=h).json()["data"]
    assert me["user"]["avatar_url"] == info["avatar_url"]

    # 非图片格式拒绝
    r = client.post(
        "/api/v1/me/avatar/upload",
        headers=h,
        files={"file": ("avatar.txt", b"not-an-image", "text/plain")},
    )
    assert r.status_code == 400, r.text


# ------------------------------------------------------------ M2 套餐 / 订单 / 积分


def test_packages_list_and_order_lifecycle(client):
    h, _ = _register(client)

    yearly = client.get("/api/v1/packages/list", params={"cycle": "yearly"}).json()["data"]
    monthly = client.get("/api/v1/packages/list", params={"cycle": "monthly"}).json()["data"]
    packs = client.get("/api/v1/packages/credit-packs").json()["data"]
    assert len(yearly) == 5 and all(p["billing_cycle"] == "yearly" for p in yearly)
    assert len(monthly) == 5 and all(p["billing_cycle"] == "monthly" for p in monthly)
    assert len(packs) == 4 and all(p["type"] == "credit_pack" for p in packs)

    # 自定义充值：500 积分 = 2500 分（1 元 = 20 积分）
    order = client.post("/api/v1/orders/credit-pack", json={"points": 500}, headers=h).json()["data"]
    assert order["status"] == "pending" and order["amount_fen"] == 2500

    pending = client.get("/api/v1/orders/pending", headers=h).json()["data"]
    assert [o["order_no"] for o in pending] == [order["order_no"]]

    listed = client.get("/api/v1/orders/list", params={"page": 1, "page_size": 20}, headers=h).json()["data"]
    assert listed["items"][0]["order_no"] == order["order_no"]

    status = client.get(f"/api/v1/orders/{order['id']}/status", headers=h).json()["data"]
    assert status == {"order_no": order["order_no"], "status": "pending", "paid_at": None}

    closed = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=h).json()["data"]
    assert closed["status"] == "closed"
    assert client.get("/api/v1/orders/pending", headers=h).json()["data"] == []


def test_subscription_cancel_and_expiring_credits(client):
    h, _ = _register(client)

    order = client.post(
        "/api/v1/orders/subscribe", json={"product_code": "creator_standard_yearly"}, headers=h
    ).json()["data"]
    client.post(f"/api/v1/pay/mock/{order['order_no']}/paid")

    sub = client.get("/api/v1/packages/subscription", headers=h).json()["data"]
    assert sub["product_code"] == "creator_standard_yearly"
    assert sub["cancel_at_period_end"] is False

    # 取消订阅 = 到期不续费，本期权益保留
    cancelled = client.post("/api/v1/packages/subscription/cancel", headers=h).json()["data"]
    assert cancelled["cancel_at_period_end"] is True
    again = client.get("/api/v1/packages/subscription", headers=h).json()["data"]
    assert again["cancel_at_period_end"] is True
    assert again["current_period_end"] == sub["current_period_end"]

    # 订阅积分 31 天有效，刚入账时落在 30 天「即将过期」窗口之外
    balance = client.get("/api/v1/credits/balance", headers=h).json()["data"]
    assert balance["by_source"]["subscribe"] == 2000
    assert client.get("/api/v1/credits/expiring", headers=h).json()["data"] == []

    tx = client.get(
        "/api/v1/credits/transactions", params={"change_type": "grant"}, headers=h
    ).json()["data"]["items"]
    assert len(tx) == 1 and tx[0]["change_type"] == "grant" and tx[0]["points"] == 2000
