"""网关服务：能力校验 → 选通道（主备 + 熔断）→ 调适配器。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import PARAM_OUT_OF_CAPABILITY, PROVIDER_FAILED, AppError
from app.core.redis_client import get_redis
from app.models.entities import ModelChannel, ModelProvider, ModelRegistry
from app.modules.gateway.base import ModelAdapter, ProviderResult, ProviderTask
from app.modules.gateway.mock_adapter import MockAdapter
from app.modules.registry import service as registry

CB_FAIL_KEY = "cb:fail:{channel_id}"
CB_OPEN_KEY = "cb:open:{channel_id}"
CB_FAIL_THRESHOLD = 3
CB_OPEN_SECONDS = 600


@dataclass
class GatewaySubmission:
    channel_id: int | None
    provider_id: int
    provider_key: str
    provider_task_id: str


def get_adapter(provider_key: str) -> ModelAdapter:
    if settings.is_mock_gateway:
        return MockAdapter(provider_key)
    # TODO(real): 按 provider_key 返回真实适配器（ark/openai/google/minimax/kling/dashscope/aggregator）
    raise AppError(
        PROVIDER_FAILED, f"供应商 {provider_key} 的真实适配器尚未接入", http_status=502
    )


# ---------------------------------------------------------------- 能力校验


def validate_params(model: ModelRegistry, params: dict[str, Any]) -> None:
    """提交前校验模型能力，不合法直接拒绝，不浪费调用。"""
    caps = model.capabilities or {}

    def _reject(msg: str, **data: Any) -> None:
        raise AppError(PARAM_OUT_OF_CAPABILITY, msg, http_status=400, data=data or None)

    prompt = params.get("prompt")
    if prompt is not None and caps.get("prompt_max") and len(str(prompt)) > int(caps["prompt_max"]):
        _reject(f"提示词超过模型上限 {caps['prompt_max']} 字", max=caps["prompt_max"])

    for key, cap_key in (
        ("duration", "durations"),
        ("resolution", "resolutions"),
        ("aspect_ratio", "aspect_ratios"),
        ("size", "size_options"),
        ("quality", "quality_options"),
    ):
        allowed = caps.get(cap_key)
        value = params.get(key)
        if allowed and value is not None and str(value) not in [str(x) for x in allowed]:
            _reject(f"模型不支持 {key}={value}", dimension=key, allowed=allowed)

    ref_images = params.get("reference_image_count")
    max_ref = caps.get("max_reference_images")
    if ref_images is not None and max_ref is not None and int(ref_images) > int(max_ref):
        _reject(f"参考图最多 {max_ref} 张", max=max_ref)

    if params.get("first_frame") and caps.get("supports_first_frame") is False:
        _reject("该模型不支持首帧图生视频", dimension="first_frame")

    max_images = params.get("max_images")
    cap_max_images = caps.get("max_images")
    if max_images is not None and cap_max_images is not None and int(max_images) > int(cap_max_images):
        _reject(f"单次最多生成 {cap_max_images} 张", max=cap_max_images)

    if params.get("has_audio") in (True, "true", "1") and caps.get("supports_audio") is False:
        _reject("该模型不支持原生音频")


# ---------------------------------------------------------------- 熔断


def _is_open(channel_id: int | None) -> bool:
    if channel_id is None:
        return False
    try:
        return bool(get_redis().exists(CB_OPEN_KEY.format(channel_id=channel_id)))
    except Exception:  # Redis 不可用时不能因为熔断状态阻塞主流程
        return False


def _record_failure(channel_id: int | None) -> None:
    if channel_id is None:
        return
    try:
        r = get_redis()
        key = CB_FAIL_KEY.format(channel_id=channel_id)
        fails = r.incr(key)
        r.expire(key, 300)
        if fails >= CB_FAIL_THRESHOLD:
            r.setex(CB_OPEN_KEY.format(channel_id=channel_id), CB_OPEN_SECONDS, "1")
    except Exception:
        pass


def _record_success(channel_id: int | None) -> None:
    if channel_id is None:
        return
    try:
        get_redis().delete(CB_FAIL_KEY.format(channel_id=channel_id))
    except Exception:
        pass


# ---------------------------------------------------------------- 提交


def _candidate_channels(
    db: Session, model: ModelRegistry, prefer: str
) -> list[tuple[ModelChannel | None, ModelProvider]]:
    rows = registry.list_channels(db, model.id)
    if not rows:
        # seed 未配置 model_channels 时，退回模型默认供应商
        provider = db.get(ModelProvider, model.provider_id)
        return [(None, provider)] if provider else []

    if prefer in ("official", "aggregator"):
        filtered = [(c, p) for c, p in rows if c.channel_type == prefer]
        rows = filtered or rows
    return [(c, p) for c, p in rows if not _is_open(c.id)] or rows


def submit(
    db: Session,
    model: ModelRegistry,
    params: dict[str, Any],
    *,
    prefer: str = "auto",
) -> GatewaySubmission:
    validate_params(model, params)
    last_error: Exception | None = None

    for channel, provider in _candidate_channels(db, model, prefer):
        adapter = get_adapter(provider.provider_key)
        provider_model_name = (
            channel.provider_model_name if channel else model.model_key
        )
        try:
            task: ProviderTask = adapter.submit(
                provider_model_name=provider_model_name,
                params=params,
                config=channel.config if channel else provider.config,
            )
        except AppError:
            raise
        except Exception as exc:  # 通道失败 → 记录并尝试下一个通道
            last_error = exc
            _record_failure(channel.id if channel else None)
            continue

        _record_success(channel.id if channel else None)
        return GatewaySubmission(
            channel_id=channel.id if channel else None,
            provider_id=provider.id,
            provider_key=provider.provider_key,
            provider_task_id=task.provider_task_id,
        )

    raise AppError(
        PROVIDER_FAILED,
        f"所有通道调用失败：{last_error}" if last_error else "没有可用通道",
        http_status=502,
    )


def poll(provider_key: str, provider_task_id: str) -> ProviderResult:
    return get_adapter(provider_key).poll(provider_task_id)


def cancel(provider_key: str, provider_task_id: str) -> bool:
    return get_adapter(provider_key).cancel(provider_task_id)
