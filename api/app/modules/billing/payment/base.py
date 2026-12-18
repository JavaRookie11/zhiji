from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass
class QrcodeResult:
    code_url: str
    trade_type: str
    prepay_id: str | None = None
    expires_at: datetime | None = None


@dataclass
class NotifyEvent:
    order_no: str
    transaction_id: str
    amount_fen: int
    paid_at: datetime
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentAdapter(Protocol):
    channel: str

    def create_qrcode(self, *, order_no: str, amount_fen: int, subject: str) -> QrcodeResult: ...

    def verify_notify(self, headers: dict[str, str], payload: dict[str, Any]) -> NotifyEvent: ...

    def query_paid(self, order_no: str) -> NotifyEvent | None: ...

    def close(self, order_no: str) -> None: ...
