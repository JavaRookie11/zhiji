from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request
from pydantic import BaseModel

from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.modules.billing import service

router = APIRouter(tags=["billing"])
packages_router = APIRouter(tags=["packages"])


class SubscribeIn(BaseModel):
    product_code: str | None = None
    points: int | None = None  # 自定义充值积分（与 product_code 二选一）


def _ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


# ------------------------------------------------------------ 套餐


@packages_router.get("/packages/list")
def packages_list(db: DbSession, cycle: str | None = Query(default=None)):
    rows = service.list_products(db, cycle=cycle, type_="subscription")
    return ok([service.product_to_dict(p) for p in rows])


@packages_router.get("/packages/credit-packs")
def credit_packs(db: DbSession):
    rows = service.list_products(db, type_="credit_pack")
    return ok([service.product_to_dict(p) for p in rows])


@packages_router.get("/packages/subscription")
def my_subscription(db: DbSession, user: CurrentUser):
    sub = service.active_subscription(db, user.id)
    if sub is None:
        return ok(None)
    return ok(
        {
            "product_code": sub.product_code,
            "tier_key": sub.tier_key,
            "billing_cycle": sub.billing_cycle,
            "status": sub.status,
            "current_period_start": sub.current_period_start.isoformat(),
            "current_period_end": sub.current_period_end.isoformat(),
            "cancel_at_period_end": bool(sub.cancel_at_period_end),
        }
    )


@packages_router.post("/packages/subscription/cancel")
def cancel_subscription(db: DbSession, user: CurrentUser):
    sub = service.cancel_subscription(db, user.id)
    return ok({"product_code": sub.product_code, "cancel_at_period_end": True})


# ------------------------------------------------------------ 订单


@router.get("/orders/list")
def orders_list(
    db: DbSession,
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return ok(service.list_orders(db, user.id, page=page, page_size=page_size))


@router.get("/orders/pending")
def orders_pending(
    db: DbSession,
    user: CurrentUser,
    plan_code: str | None = None,
    package_type: str | None = None,
):
    rows = service.pending_orders(db, user.id, plan_code=plan_code, package_type=package_type)
    return ok([service.order_to_dict(o) for o in rows])


@router.post("/orders/subscribe")
def orders_subscribe(body: SubscribeIn, request: Request, db: DbSession, user: CurrentUser):
    order = service.create_order(
        db, user=user, product_code=body.product_code, points=body.points, client_ip=_ip(request)
    )
    return ok(service.order_to_dict(order))


@router.post("/orders/credit-pack")
def orders_credit_pack(body: SubscribeIn, request: Request, db: DbSession, user: CurrentUser):
    order = service.create_order(
        db, user=user, product_code=body.product_code, points=body.points, client_ip=_ip(request)
    )
    return ok(service.order_to_dict(order))


@router.get("/orders/{order_id}")
def order_detail(order_id: int, db: DbSession, user: CurrentUser):
    return ok(service.order_to_dict(service.get_order(db, user.id, order_id)))


@router.get("/orders/{order_id}/status")
def order_status(order_id: int, db: DbSession, user: CurrentUser):
    order = service.get_order(db, user.id, order_id)
    return ok(
        {
            "order_no": order.order_no,
            "status": order.status,
            "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        }
    )


@router.post("/orders/{order_id}/cancel")
def order_cancel(order_id: int, db: DbSession, user: CurrentUser):
    return ok(service.order_to_dict(service.cancel_order(db, user_id=user.id, order_id=order_id)))


@router.post("/orders/{order_id}/wechat/qrcode")
def order_wechat_qrcode(order_id: int, db: DbSession, user: CurrentUser):
    order = service.create_qrcode(db, user_id=user.id, order_id=order_id, channel="wechat")
    return ok(service.order_to_dict(order))


@router.post("/orders/{order_id}/alipay/qrcode")
def order_alipay_qrcode(order_id: int, db: DbSession, user: CurrentUser):
    order = service.create_qrcode(db, user_id=user.id, order_id=order_id, channel="alipay")
    return ok(service.order_to_dict(order))


@router.post("/orders/{order_id}/refresh-qrcode")
def order_refresh_qrcode(order_id: int, db: DbSession, user: CurrentUser):
    order = service.get_order(db, user.id, order_id)
    channel = order.pay_channel or "wechat"
    refreshed = service.create_qrcode(db, user_id=user.id, order_id=order_id, channel=channel)
    return ok(service.order_to_dict(refreshed))


# ------------------------------------------------------------ 支付回调（不走 JWT）


@router.post("/pay/notify/{channel}")
async def pay_notify(channel: str, request: Request, db: DbSession):
    try:
        payload: dict[str, Any] = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    headers = {k.lower(): v for k, v in request.headers.items()}
    return ok(service.handle_notify(db, channel=channel, headers=headers, payload=payload))


@router.post("/pay/mock/{order_no}/paid")
def pay_mock_paid(order_no: str, db: DbSession):
    return ok(service.mock_paid(db, order_no))
