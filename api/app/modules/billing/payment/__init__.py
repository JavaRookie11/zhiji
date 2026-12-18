"""支付渠道适配器。"""

from __future__ import annotations

from app.core.config import settings
from app.core.errors import param_error
from app.modules.billing.payment.base import NotifyEvent, PaymentAdapter, QrcodeResult
from app.modules.billing.payment.mock import MockAlipayAdapter, MockWechatAdapter
from app.modules.billing.payment.real import AlipayFaceToFaceAdapter, WechatNativeAdapter

_MOCK = {"wechat": MockWechatAdapter(), "alipay": MockAlipayAdapter()}
_REAL = {"wechat": WechatNativeAdapter(), "alipay": AlipayFaceToFaceAdapter()}


def get_payment_adapter(channel: str) -> PaymentAdapter:
    if channel not in ("wechat", "alipay"):
        raise param_error(f"不支持的支付渠道：{channel}")
    return _MOCK[channel] if settings.is_mock_payment else _REAL[channel]


__all__ = ["NotifyEvent", "PaymentAdapter", "QrcodeResult", "get_payment_adapter"]
