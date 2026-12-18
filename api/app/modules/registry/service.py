"""模型 / 通道 / 计价 的读取逻辑。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import MODEL_NOT_FOUND, AppError, not_found
from app.models.entities import ModelChannel, ModelPricing, ModelProvider, ModelRegistry


def get_model_by_key(db: Session, model_key: str, *, only_enabled: bool = True) -> ModelRegistry:
    stmt = select(ModelRegistry).where(ModelRegistry.model_key == model_key)
    if only_enabled:
        stmt = stmt.where(ModelRegistry.status == 1)
    model = db.execute(stmt).scalar_one_or_none()
    if model is None:
        raise AppError(MODEL_NOT_FOUND, f"模型不存在：{model_key}", http_status=404)
    return model


def get_model(db: Session, model_id: int) -> ModelRegistry:
    model = db.get(ModelRegistry, model_id)
    if model is None:
        raise AppError(MODEL_NOT_FOUND, "模型不存在", http_status=404)
    return model


def list_models(
    db: Session,
    *,
    capability: str | None = None,
    scene: str | None = None,
    only_visible: bool = True,
) -> list[ModelRegistry]:
    stmt = select(ModelRegistry).where(ModelRegistry.status == 1)
    if only_visible:
        stmt = stmt.where(ModelRegistry.is_visible == 1)
    if capability:
        stmt = stmt.where(ModelRegistry.capability == capability)
    stmt = stmt.order_by(ModelRegistry.sort_order, ModelRegistry.id)
    rows = list(db.execute(stmt).scalars())
    if scene:
        rows = [m for m in rows if scene in (m.scenes or [])]
    return rows


def get_pricing(db: Session, model_id: int, now: datetime | None = None) -> ModelPricing:
    now = now or datetime.now()
    stmt = (
        select(ModelPricing)
        .where(
            ModelPricing.model_id == model_id,
            ModelPricing.status == 1,
            (ModelPricing.effective_from.is_(None)) | (ModelPricing.effective_from <= now),
            (ModelPricing.effective_to.is_(None)) | (ModelPricing.effective_to > now),
        )
        # MySQL DESC 排序本身就把 NULL 放最后，不需要（也不支持）NULLS LAST
        .order_by(ModelPricing.effective_from.desc(), ModelPricing.id.desc())
        .limit(1)
    )
    pricing = db.execute(stmt).scalar_one_or_none()
    if pricing is None:
        raise not_found("该模型未配置计价规则")
    return pricing


def list_channels(db: Session, model_id: int) -> list[tuple[ModelChannel, ModelProvider]]:
    stmt = (
        select(ModelChannel, ModelProvider)
        .join(ModelProvider, ModelProvider.id == ModelChannel.provider_id)
        .where(
            ModelChannel.model_id == model_id,
            ModelChannel.status == 1,
            ModelProvider.status == 1,
        )
        .order_by(ModelChannel.priority, ModelChannel.id)
    )
    return list(db.execute(stmt).all())


def model_to_dict(model: ModelRegistry, pricing: ModelPricing | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": model.id,
        "model_key": model.model_key,
        "capability": model.capability,
        "display_name": model.display_name,
        "description": model.description,
        "capabilities": model.capabilities or {},
        "scenes": model.scenes or [],
        "sort_order": model.sort_order,
    }
    if pricing is not None:
        data["pricing"] = {
            "billing_mode": pricing.billing_mode,
            "unit_points": pricing.unit_points,
            "min_points": pricing.min_points,
            "max_points": pricing.max_points,
            "formula": pricing.formula or {},
        }
    return data
