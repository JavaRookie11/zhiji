"""订单和支付：选套餐/积分包 → 下单 → 扫码 → 渠道回调 → 发积分或开订阅。

下单和回调是两条独立链路。下单只落 pending 订单，不碰积分；真正到账要等支付渠道回调验签通过。
所以这条线最怕两件事：同一笔支付重复回调、回调金额和订单金额对不上。前者靠 transaction_id
唯一约束兜底，后者在发积分之前硬校验，宁可让回调失败转人工，也不能多发积分。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_store import get_config_int
from app.core.errors import (
    AMOUNT_MISMATCH,
    NOTIFY_SIGN_INVALID,
    ORDER_CLOSED,
    PENDING_ORDER_EXISTS,
    PRECONDITION_FAILED,
    AppError,
    not_found,
    param_error,
)
from app.core.ids import gen_order_no
from app.models.entities import (
    Order,
    OrderPayment,
    PaymentNotification,
    Product,
    Subscription,
    User,
)
from app.modules.billing.payment import get_payment_adapter
from app.modules.credits import service as credits

# 1 元 = 20 积分，和 products 表、system_configs.points_per_fen 的比例保持一致。
POINTS_PER_FEN = 0.2
MIN_CUSTOM_FEN = 100  # 自定义充值最低 1 元


# ---------------------------------------------------------------- 套餐


def list_products(db: Session, *, cycle: str | None = None, type_: str | None = None) -> list[Product]:
    YuJu = select(Product).where(Product.status == 1)
    if cycle:
        YuJu = YuJu.where(Product.billing_cycle == cycle)
    if type_:
        YuJu = YuJu.where(Product.type == type_)
    return list(db.execute(YuJu.order_by(Product.sort_order, Product.id)).scalars())


def get_product(db: Session, product_code: str) -> Product:
    ShangPin = db.execute(
        select(Product).where(Product.product_code == product_code, Product.status == 1)
    ).scalar_one_or_none()
    if ShangPin is None:
        raise not_found(f"商品不存在：{product_code}")
    return ShangPin


def product_to_dict(ShangPin: Product) -> dict[str, Any]:
    return {
        "product_code": ShangPin.product_code,
        "type": ShangPin.type,
        "tier_key": ShangPin.tier_key,
        "name": ShangPin.name,
        "billing_cycle": ShangPin.billing_cycle,
        "price_fen": ShangPin.price_fen,
        "original_price_fen": ShangPin.original_price_fen,
        "credits": ShangPin.credits,
        "credits_per_month": ShangPin.credits_per_month,
        "features": ShangPin.features or [],
        "is_highlight": bool(ShangPin.is_highlight),
        "sort_order": ShangPin.sort_order,
    }


def active_subscription(db: Session, user_id: int) -> Subscription | None:
    DangQianShiJian = datetime.now()
    return db.execute(
        select(Subscription)
        .where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.current_period_end > DangQianShiJian,
        )
        .order_by(Subscription.current_period_end.desc())
        .limit(1)
    ).scalar_one_or_none()


def cancel_subscription(db: Session, user_id: int) -> Subscription:
    DingYue = active_subscription(db, user_id)
    if DingYue is None:
        raise not_found("当前没有生效中的订阅")
    # 不立刻停掉权益，只标记到期不续；已经付过的周期要让人用完。
    DingYue.cancel_at_period_end = 1
    DingYue.updated_at = datetime.now()
    db.commit()
    return DingYue


# ---------------------------------------------------------------- 订单


def pending_orders(
    db: Session,
    user_id: int,
    *,
    plan_code: str | None = None,
    package_type: str | None = None,
    lock: bool = False,
) -> list[Order]:
    DangQianShiJian = datetime.now()
    YuJu = select(Order).where(
        Order.user_id == user_id,
        Order.status == "pending",
        Order.expires_at > DangQianShiJian,
    )
    if plan_code:
        YuJu = YuJu.where(Order.product_code == plan_code)
    if package_type:
        YuJu = YuJu.where(Order.order_type == package_type)
    YuJu = YuJu.order_by(Order.id.desc())
    if lock:
        # 加锁读走最新已提交数据，避免 REPEATABLE READ 下拿到旧快照漏掉并发刚创建的订单
        YuJu = YuJu.with_for_update()
    return list(db.execute(YuJu).scalars())


def create_order(
    db: Session,
    *,
    user: User,
    product_code: str | None = None,
    points: int | None = None,
    client_ip: str | None = None,
) -> Order:
    """订阅和积分包共用一套下单逻辑；区别只在商品快照和后续发货方式。"""
    DangQianShiJian = datetime.now()

    # 同一用户的下单请求串行化：否则两个并发请求都可能通过「没有待支付订单」检查，生成两笔 pending 订单。
    db.execute(select(User.id).where(User.id == user.id).with_for_update())

    if points is not None:
        if points <= 0:
            raise param_error("充值积分必须大于 0")
        JinEFen = int(round(points / POINTS_PER_FEN))
        if JinEFen < MIN_CUSTOM_FEN:
            raise param_error("自定义充值最低 1 元")
        DingDanLeiXing = "credit_pack"
        ShangPinBianMa = "custom_points"
        KuaiZhao: dict[str, Any] = {
            "product_code": ShangPinBianMa,
            "type": "credit_pack",
            "name": "自定义充值",
            "credits": points,
            "price_fen": JinEFen,
        }
    else:
        if not product_code:
            raise param_error("product_code 或 points 必填其一")
        ShangPin = get_product(db, product_code)
        # orders.order_type 的取值和 schema 注释对齐：subscribe / credit_pack。
        DingDanLeiXing = "subscribe" if ShangPin.type == "subscription" else ShangPin.type
        ShangPinBianMa = ShangPin.product_code
        KuaiZhao = product_to_dict(ShangPin)

    # 一期不支持套餐变更：已有生效订阅时，再买订阅会把自己绕进退款和周期叠加，先拦住。
    if DingDanLeiXing == "subscribe" and active_subscription(db, user.id) is not None:
        raise AppError(
            PRECONDITION_FAILED,
            "您已有生效中的订阅，暂不支持变更套餐，请到期后再购买",
            http_status=409,
        )

    # 待支付订单只能有一笔：否则用户连点两次会生成两个二维码，回调时容易重复发货。
    WeiFuKuanDingDan = pending_orders(db, user.id, lock=True)
    if WeiFuKuanDingDan:
        raise AppError(
            PENDING_ORDER_EXISTS,
            "您有一笔订单尚未完成支付",
            http_status=409,
            data={"orders": [order_to_dict(DingDan) for DingDan in WeiFuKuanDingDan]},
        )

    GuoQiFenZhong = get_config_int(db, "order_expire_minutes", settings.order_expire_minutes)
    DingDan = Order(
        order_no=gen_order_no(),
        space_id=0,
        user_id=user.id,
        product_code=ShangPinBianMa,
        product_snapshot=KuaiZhao,
        order_type=DingDanLeiXing,
        amount_fen=KuaiZhao["price_fen"],
        status="pending",
        expires_at=DangQianShiJian + timedelta(minutes=GuoQiFenZhong),
        client_ip=client_ip,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(DingDan)
    db.commit()
    db.refresh(DingDan)
    return DingDan


def get_order(db: Session, user_id: int, order_id: int) -> Order:
    DingDan = db.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user_id)
    ).scalar_one_or_none()
    if DingDan is None:
        raise not_found("订单不存在")
    return DingDan


def order_to_dict(DingDan: Order) -> dict[str, Any]:
    # 对外的 key 继续用英文，前端和订单接口都按这套字段取数。
    return {
        "id": DingDan.id,
        "order_no": DingDan.order_no,
        "product_code": DingDan.product_code,
        "product_snapshot": DingDan.product_snapshot,
        "order_type": DingDan.order_type,
        "amount_fen": DingDan.amount_fen,
        "pay_channel": DingDan.pay_channel,
        "trade_type": DingDan.trade_type,
        "qrcode_url": DingDan.qrcode_url,
        "qrcode_expires_at": DingDan.qrcode_expires_at.isoformat() if DingDan.qrcode_expires_at else None,
        "status": DingDan.status,
        "expires_at": DingDan.expires_at.isoformat() if DingDan.expires_at else None,
        "paid_at": DingDan.paid_at.isoformat() if DingDan.paid_at else None,
        "created_at": DingDan.created_at.isoformat() if DingDan.created_at else None,
    }


def create_qrcode(db: Session, *, user_id: int, order_id: int, channel: str) -> Order:
    DingDan = get_order(db, user_id, order_id)
    if DingDan.status != "pending":
        raise AppError(ORDER_CLOSED, f"订单状态为 {DingDan.status}，无法发起支付", http_status=409)
    if DingDan.expires_at <= datetime.now():
        # 过期订单先关掉再报错，避免用户拿一个已经不可能支付的码去扫。
        DingDan.status = "closed"
        DingDan.closed_at = datetime.now()
        db.commit()
        raise AppError(ORDER_CLOSED, "订单已超时关闭", http_status=409)

    ZhiFuTongDao = get_payment_adapter(channel)
    ShangPinMingCheng = str((DingDan.product_snapshot or {}).get("name") or "积分充值")
    ZhiFuJieGuo = ZhiFuTongDao.create_qrcode(
        order_no=DingDan.order_no, amount_fen=DingDan.amount_fen, subject=ShangPinMingCheng
    )
    DingDan.pay_channel = channel
    DingDan.trade_type = ZhiFuJieGuo.trade_type
    DingDan.prepay_id = ZhiFuJieGuo.prepay_id
    DingDan.qrcode_url = ZhiFuJieGuo.code_url
    DingDan.qrcode_expires_at = ZhiFuJieGuo.expires_at
    DingDan.updated_at = datetime.now()
    db.commit()
    db.refresh(DingDan)
    return DingDan


def cancel_order(db: Session, *, user_id: int, order_id: int) -> Order:
    DingDan = get_order(db, user_id, order_id)
    if DingDan.status != "pending":
        raise AppError(ORDER_CLOSED, f"订单状态为 {DingDan.status}，无法取消", http_status=409)
    DingDan.status = "closed"
    DingDan.closed_at = datetime.now()
    DingDan.updated_at = DingDan.closed_at
    if DingDan.pay_channel:
        try:
            get_payment_adapter(DingDan.pay_channel).close(DingDan.order_no)
        except AppError:
            # 渠道关单失败不影响本地关单；本地先关，渠道侧交给对账/定时关单补偿。
            pass
    db.commit()
    return DingDan


def close_expired_orders(db: Session) -> int:
    DangQianShiJian = datetime.now()
    GuoQiDingDanLieBiao = list(
        db.execute(
            select(Order)
            .where(Order.status == "pending", Order.expires_at <= DangQianShiJian)
            .with_for_update()
        ).scalars()
    )
    for DingDan in GuoQiDingDanLieBiao:
        DingDan.status = "closed"
        DingDan.closed_at = DangQianShiJian
        DingDan.updated_at = DangQianShiJian
        if DingDan.pay_channel:
            try:
                get_payment_adapter(DingDan.pay_channel).close(DingDan.order_no)
            except AppError:
                pass
    db.commit()
    return len(GuoQiDingDanLieBiao)


def list_orders(db: Session, user_id: int, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    YuJu = select(Order).where(Order.user_id == user_id).order_by(Order.id.desc())
    DingDanLieBiao = list(
        db.execute(YuJu.offset((page - 1) * page_size).limit(page_size)).scalars()
    )
    return {
        "items": [order_to_dict(DingDan) for DingDan in DingDanLieBiao],
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------- 回调


def _notification_exists(db: Session, QuDao: str, JiaoYiHao: str) -> bool:
    return (
        db.execute(
            select(PaymentNotification.id).where(
                PaymentNotification.channel == QuDao,
                PaymentNotification.transaction_id == JiaoYiHao,
            )
        ).first()
        is not None
    )


def handle_notify(
    db: Session, *, channel: str, headers: dict[str, str], payload: dict[str, Any]
) -> dict[str, Any]:
    """支付渠道异步回调。这里不走 JWT，只认渠道签名；同一个 transaction_id 只能发一次货。"""
    ZhiFuTongDao = get_payment_adapter(channel)
    DangQianShiJian = datetime.now()

    try:
        ZhiFuTongZhi = ZhiFuTongDao.verify_notify(headers, payload)
    except AppError:
        # 验签失败也要留证据，方便排查是配置错了、证书过期，还是有人在伪造回调。
        JiaoYiHao = str(
            payload.get("transaction_id") or f"INVALID-{int(DangQianShiJian.timestamp() * 1000)}"
        )
        if not _notification_exists(db, channel, JiaoYiHao):
            db.add(
                PaymentNotification(
                    channel=channel,
                    transaction_id=JiaoYiHao[:64],
                    order_no=str(payload.get("out_trade_no") or "")[:40] or None,
                    verify_result=0,
                    raw=payload,
                    created_at=DangQianShiJian,
                )
            )
            db.commit()
        raise

    if _notification_exists(db, channel, ZhiFuTongZhi.transaction_id):
        return {"duplicate": True, "order_no": ZhiFuTongZhi.order_no}

    db.add(
        PaymentNotification(
            channel=channel,
            transaction_id=ZhiFuTongZhi.transaction_id,
            order_no=ZhiFuTongZhi.order_no,
            verify_result=1,
            raw=payload,
            created_at=DangQianShiJian,
        )
    )
    try:
        db.flush()
    except IntegrityError:
        # 并发回调都越过了上面的存在性检查，唯一索引在这里拦住后到的那个，按重复回调返回。
        db.rollback()
        return {"duplicate": True, "order_no": ZhiFuTongZhi.order_no}

    DingDan = db.execute(
        select(Order).where(Order.order_no == ZhiFuTongZhi.order_no).with_for_update()
    ).scalar_one_or_none()
    if DingDan is None:
        db.commit()
        raise not_found(f"回调订单不存在：{ZhiFuTongZhi.order_no}")

    DingDan.notify_count += 1
    if DingDan.status == "paid":
        db.commit()
        return {"duplicate": True, "order_no": DingDan.order_no}
    if DingDan.status not in ("pending", "closed"):
        # refunded 等状态：钱可能已经退过，不能再发积分；留痕让财务人工看。
        db.commit()
        return {"ignored": True, "order_no": DingDan.order_no, "status": DingDan.status}

    if ZhiFuTongZhi.amount_fen != DingDan.amount_fen:
        db.commit()
        raise AppError(
            AMOUNT_MISMATCH,
            f"回调金额 {ZhiFuTongZhi.amount_fen} 与订单金额 {DingDan.amount_fen} 不一致",
            http_status=400,
        )

    db.add(
        OrderPayment(
            order_id=DingDan.id,
            order_no=DingDan.order_no,
            channel=channel,
            transaction_id=ZhiFuTongZhi.transaction_id,
            amount_fen=ZhiFuTongZhi.amount_fen,
            raw_payload=payload,
            paid_at=ZhiFuTongZhi.paid_at,
            created_at=DangQianShiJian,
        )
    )
    try:
        db.flush()
    except IntegrityError:
        # 同一笔交易被并发通知两次，唯一索引会在这里拦住；回滚后按重复回调返回。
        db.rollback()
        return {"duplicate": True, "order_no": DingDan.order_no}

    DingDan.status = "paid"
    DingDan.paid_at = ZhiFuTongZhi.paid_at
    DingDan.pay_channel = channel
    DingDan.updated_at = DangQianShiJian

    _fulfill(db, DingDan)

    TongZhiJiLu = db.execute(
        select(PaymentNotification).where(
            PaymentNotification.channel == channel,
            PaymentNotification.transaction_id == ZhiFuTongZhi.transaction_id,
        )
    ).scalar_one()
    TongZhiJiLu.processed_at = datetime.now()
    db.commit()
    return {"paid": True, "order_no": DingDan.order_no, "user_id": DingDan.user_id}


def _fulfill(db: Session, DingDan: Order) -> None:
    """支付成功后发货：订阅先开周期再发积分，积分包直接发。"""
    KuaiZhao = DingDan.product_snapshot or {}
    ZengSongJiFen = int(KuaiZhao.get("credits") or 0)
    if ZengSongJiFen <= 0:
        return

    DangQianShiJian = datetime.now()
    if DingDan.order_type == "subscribe":
        YouXiaoTianShu = get_config_int(
            db, "subscribe_points_valid_days", settings.subscribe_points_valid_days
        )
        ZhangQi = KuaiZhao.get("billing_cycle") or "monthly"
        ZhouQiTianShu = {"monthly": 31, "quarterly": 92, "yearly": 366}.get(ZhangQi, 31)
        DingYue = active_subscription(db, DingDan.user_id)
        if DingYue is None:
            DingYue = Subscription(
                space_id=0,
                user_id=DingDan.user_id,
                product_code=DingDan.product_code,
                tier_key=KuaiZhao.get("tier_key"),
                billing_cycle=ZhangQi,
                status="active",
                current_period_start=DangQianShiJian,
                current_period_end=DangQianShiJian + timedelta(days=ZhouQiTianShu),
                cancel_at_period_end=0,
                source_order_id=DingDan.id,
                created_at=DangQianShiJian,
                updated_at=DangQianShiJian,
            )
            db.add(DingYue)
        else:
            # 正常下单时已经被拦截；这里只处理并发/补单，把周期往后顺延。
            DingYue.current_period_end = DingYue.current_period_end + timedelta(days=ZhouQiTianShu)
            DingYue.updated_at = DangQianShiJian

        credits.grant(
            db,
            DingDan.user_id,
            ZengSongJiFen,
            "subscribe",
            source_id=DingDan.id,
            order_id=DingDan.id,
            expires_at=DangQianShiJian + timedelta(days=YouXiaoTianShu),
            remark=f"订阅到账 {KuaiZhao.get('name', '')}",
        )
    else:
        YouXiaoTianShu = get_config_int(
            db, "purchase_points_valid_days", settings.purchase_points_valid_days
        )
        credits.grant(
            db,
            DingDan.user_id,
            ZengSongJiFen,
            "purchase",
            source_id=DingDan.id,
            order_id=DingDan.id,
            expires_at=DangQianShiJian + timedelta(days=YouXiaoTianShu),
            remark=f"充值到账 {KuaiZhao.get('name', '')}",
        )


def mock_paid(db: Session, order_no: str) -> dict[str, Any]:
    """开发期模拟扫码支付，只在 PAYMENT_PROVIDER=mock 时可用。"""
    if not settings.is_mock_payment:
        raise not_found("当前不是 mock 支付通道")
    DingDan = db.execute(select(Order).where(Order.order_no == order_no)).scalar_one_or_none()
    if DingDan is None:
        raise not_found("订单不存在")
    ZhiFuZaiHe = {
        "out_trade_no": DingDan.order_no,
        "transaction_id": f"MOCKTXN{DingDan.order_no}",
        "amount_fen": DingDan.amount_fen,
        "mock_sign": f"mock-sign-{DingDan.order_no}",
    }
    return handle_notify(
        db, channel=DingDan.pay_channel or "wechat", headers={}, payload=ZhiFuZaiHe
    )
