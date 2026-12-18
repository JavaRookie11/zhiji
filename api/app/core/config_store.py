"""system_configs 读取（运营可改的运行时配置）。"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import SystemConfig


def get_config(db: Session, key: str, default: Any = None) -> Any:
    row = db.get(SystemConfig, key)
    if row is None or row.config_value is None:
        return default
    value = row.config_value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def get_config_int(db: Session, key: str, default: int) -> int:
    try:
        return int(get_config(db, key, default))
    except (TypeError, ValueError):
        return default
