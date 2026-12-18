"""Mock 支付通道：M0 用它跑通「下单 → 扫码 → 回调 → 发积分」全链路。

回调验签仍然走真实代码路径：payload 必须带 mock_sign = "mock-sign-{order_no}"，
否则按验签失败处理——换成真实渠道时只需要替换验签实现。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.core.errors import NOTIFY_SIGN_INVALID, AppError
from app.modules.billing.payment.base import NotifyEvent, QrcodeResult


class _MockBase:
    channel = "mock"
    _scheme = "mock://"
    _trade_type = "NATIVE"

    def create_qrcode(self, *, order_no: str, amount_fen: int, subject: str) -> QrcodeResult:
        return QrcodeResult(
            code_url=f"{self._scheme}{order_no}",
            trade_type=self._trade_type,
            prepay_id=f"MOCKPREPAY{order_no}",
            expires_at=datetime.now() + timedelta(minutes=120),
        )

    def verify_notify(self, headers: dict[str, str], payload: dict[str, Any]) -> NotifyEvent:
        order_no = str(payload.get("out_trade_no") or payload.get("order_no") or "")
        expected = f"mock-sign-{order_no}"
        if not order_no or payload.get("mock_sign") != expected:
            raise AppError(NOTIFY_SIGN_INVALID, "回调验签失败", http_status=400)
        return NotifyEvent(
            order_no=order_no,
            transaction_id=str(payload.get("transaction_id") or f"MOCKTXN{order_no}"),
            amount_fen=int(payload.get("amount_fen") or 0),
            paid_at=datetime.now(),
            raw=payload,
        )

    def query_paid(self, order_no: str) -> NotifyEvent | None:
        return None  # mock 通道不做主动查单

    def close(self, order_no: str) -> None:
        return None


class MockWechatAdapter(_MockBase):
    channel = "wechat"
    _scheme = "weixin://wxpay/bizpayurl?pr=MOCK"
    _trade_type = "NATIVE"


class MockAlipayAdapter(_MockBase):
    channel = "alipay"
    _scheme = "https://qr.alipay.com/mock/"
    _trade_type = "FACE_TO_FACE"
