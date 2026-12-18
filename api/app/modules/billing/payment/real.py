"""真实支付渠道适配器（待接入凭证）。

接入前需要补齐 .env 里的：
    微信：WECHAT_APP_ID / WECHAT_MCH_ID / WECHAT_SERIAL_NO / WECHAT_PRIVATE_KEY_PATH /
          WECHAT_API_V3_KEY / WECHAT_NOTIFY_URL
    支付宝：ALIPAY_APP_ID / ALIPAY_PRIVATE_KEY_PATH / ALIPAY_PUBLIC_KEY_PATH / ALIPAY_NOTIFY_URL

实现要点（不要省）：
    微信 Native：POST /v3/pay/transactions/native，out_trade_no = orders.order_no；
                回调验签用平台证书 + AEAD_AES_256_GCM 解密 resource；回调必须幂等。
    支付宝当面付：alipay.trade.precreate 生成 qr_code；回调 RSA2 验签。
"""

from __future__ import annotations

from typing import Any

from app.core.errors import PROVIDER_FAILED, AppError
from app.modules.billing.payment.base import NotifyEvent, QrcodeResult


class _NotImplementedAdapter:
    channel = "real"
    _name = "real"

    def _raise(self, action: str) -> None:
        raise AppError(
            PROVIDER_FAILED,
            f"{self._name} 真实通道尚未接入（{action}），请先配置商户凭证或把 PAYMENT_PROVIDER 设为 mock",
            http_status=501,
        )

    def create_qrcode(self, *, order_no: str, amount_fen: int, subject: str) -> QrcodeResult:
        self._raise("下单")

    def verify_notify(self, headers: dict[str, str], payload: dict[str, Any]) -> NotifyEvent:
        self._raise("回调验签")

    def query_paid(self, order_no: str) -> NotifyEvent | None:
        self._raise("查单")

    def close(self, order_no: str) -> None:
        self._raise("关单")


class WechatNativeAdapter(_NotImplementedAdapter):
    channel = "wechat"
    _name = "微信 Native"


class AlipayFaceToFaceAdapter(_NotImplementedAdapter):
    channel = "alipay"
    _name = "支付宝当面付"
