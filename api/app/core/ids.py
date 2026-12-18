"""对外编号生成：订单号 / 任务号 / 文件号。"""

from __future__ import annotations

import secrets
from datetime import datetime


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S")


def _rand(n: int = 4) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(n))


def gen_order_no() -> str:
    """同时作为微信 / 支付宝 out_trade_no，长度 ≤ 32。"""
    return f"ORD{_stamp()}{_rand(6)}"


def gen_task_no() -> str:
    return f"T{_stamp()}{_rand(6)}"


def gen_file_no() -> str:
    return f"F{_stamp()}{_rand(6)}"
