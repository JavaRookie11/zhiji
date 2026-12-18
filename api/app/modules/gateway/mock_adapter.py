"""Mock 适配器：M0 阶段代替真实供应商。

行为：提交后立刻返回任务号；轮询时未满 MOCK_TASK_SECONDS 返回 running，
之后返回 succeeded + 占位素材（由 API 自身 /static/mock 提供）。
params 里带 mock_fail=true 时返回 failed，用于验证「失败退回积分」。
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from app.core.config import settings
from app.core.redis_client import get_redis
from app.modules.gateway.base import ProviderResult, ProviderTask

KEY_PREFIX = "mock:task:"


class MockAdapter:
    provider_key = "mock"

    def __init__(self, provider_key: str = "mock") -> None:
        self.provider_key = provider_key

    def submit(
        self, *, provider_model_name: str, params: dict[str, Any], config: dict[str, Any] | None
    ) -> ProviderTask:
        task_id = f"MOCK-{uuid.uuid4().hex[:16]}"
        payload = {
            "provider_model_name": provider_model_name,
            "params": params,
            "submitted_at": time.time(),
            "mock_fail": bool(params.get("mock_fail")),
        }
        get_redis().setex(KEY_PREFIX + task_id, 3600, json.dumps(payload))
        return ProviderTask(provider_task_id=task_id, raw={"mock": True})

    def poll(self, provider_task_id: str) -> ProviderResult:
        raw = get_redis().get(KEY_PREFIX + provider_task_id)
        if not raw:
            return ProviderResult(
                status="failed", error_code="MOCK_TASK_GONE", error_msg="mock 任务不存在或已过期"
            )
        data = json.loads(raw)
        elapsed = time.time() - float(data["submitted_at"])
        if elapsed < settings.mock_task_seconds:
            return ProviderResult(status="running", raw={"elapsed": round(elapsed, 2)})
        if data.get("mock_fail"):
            return ProviderResult(
                status="failed", error_code="MOCK_FAILED", error_msg="mock 通道按参数模拟失败"
            )
        return ProviderResult(
            status="succeeded",
            assets=self._assets(data["params"]),
            usage={"mock": True},
            raw={"elapsed": round(elapsed, 2)},
        )

    def cancel(self, provider_task_id: str) -> bool:
        get_redis().delete(KEY_PREFIX + provider_task_id)
        return True

    @staticmethod
    def _assets(params: dict[str, Any]) -> list[dict[str, Any]]:
        output = params.get("output_type")
        if output == "audio":
            return [
                {
                    "asset_type": "audio",
                    "url": "/static/mock/audio-1.mp3",
                    "duration_ms": int(float(params.get("duration") or 3) * 1000),
                }
            ]
        if output == "text":
            return [
                {
                    "asset_type": "text",
                    "url": "/static/mock/text-1.txt",
                }
            ]
        count = int(params.get("max_images") or 1)
        if params.get("duration"):
            return [
                {
                    "asset_type": "video",
                    "url": "/static/mock/video-1.mp4",
                    "thumbnail_url": "/static/mock/image-1.png",
                    "duration_ms": int(float(params["duration"]) * 1000),
                }
            ]
        return [
            {
                "asset_type": "image",
                "url": f"/static/mock/image-{(i % 3) + 1}.png",
                "thumbnail_url": f"/static/mock/image-{(i % 3) + 1}.png",
            }
            for i in range(max(1, min(count, 4)))
        ]
