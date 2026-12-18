"""适配器接口。

M0 用同步接口（httpx sync）：提交是短请求，轮询在 Celery Worker 里跑，
同步语义和账本事务最好对齐。真实供应商接入后如需并发，再评估异步化。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ProviderTask:
    provider_task_id: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderResult:
    status: str  # running | succeeded | failed | canceled
    assets: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_msg: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class ModelAdapter(Protocol):
    provider_key: str

    def submit(
        self, *, provider_model_name: str, params: dict[str, Any], config: dict[str, Any] | None
    ) -> ProviderTask: ...

    def poll(self, provider_task_id: str) -> ProviderResult: ...

    def cancel(self, provider_task_id: str) -> bool: ...
