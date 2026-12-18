"""后台业务：模型 / 通道 / 计价。改价必须留痕（model_pricing_history + audit_logs）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import not_found, param_error
from app.models.entities import (
    ModelChannel,
    ModelPricing,
    ModelPricingHistory,
    ModelProvider,
    ModelRegistry,
)


# ---------------------------------------------------------------- 供应商


def list_providers(db: Session) -> list[dict[str, Any]]:
    rows = list(db.execute(select(ModelProvider).order_by(ModelProvider.id)).scalars())
    return [
        {
            "id": p.id,
            "provider_key": p.provider_key,
            "name": p.name,
            "type": p.type,
            "base_url": p.base_url,
            "priority": p.priority,
            "status": p.status,
        }
        for p in rows
    ]


# ---------------------------------------------------------------- 模型


def list_models(db: Session, *, capability: str | None = None) -> list[dict[str, Any]]:
    stmt = select(ModelRegistry)
    if capability:
        stmt = stmt.where(ModelRegistry.capability == capability)
    models = list(db.execute(stmt.order_by(ModelRegistry.sort_order, ModelRegistry.id)).scalars())
    out = []
    for m in models:
        provider = db.get(ModelProvider, m.provider_id)
        out.append(
            {
                "id": m.id,
                "model_key": m.model_key,
                "provider_id": m.provider_id,
                "provider_key": provider.provider_key if provider else None,
                "capability": m.capability,
                "display_name": m.display_name,
                "description": m.description,
                "capabilities": m.capabilities or {},
                "scenes": m.scenes or [],
                "is_visible": bool(m.is_visible),
                "sort_order": m.sort_order,
                "status": m.status,
                "channels": list_channels(db, m.id),
                "pricing": [_pricing_dict(p) for p in list_pricing(db, m.id)],
            }
        )
    return out


def create_model(db: Session, data: dict[str, Any]) -> ModelRegistry:
    if not data.get("model_key") or not data.get("capability"):
        raise param_error("model_key 与 capability 必填")
    exists = db.execute(
        select(ModelRegistry).where(ModelRegistry.model_key == data["model_key"])
    ).scalar_one_or_none()
    if exists is not None:
        raise param_error(f"模型已存在：{data['model_key']}")
    if db.get(ModelProvider, data.get("provider_id")) is None:
        raise param_error("provider_id 不存在")
    now = datetime.now()
    model = ModelRegistry(
        model_key=data["model_key"],
        provider_id=data["provider_id"],
        capability=data["capability"],
        display_name=data.get("display_name") or data["model_key"],
        description=data.get("description"),
        capabilities=data.get("capabilities") or {},
        scenes=data.get("scenes") or [],
        is_visible=int(data.get("is_visible", 1)),
        sort_order=int(data.get("sort_order", 100)),
        status=int(data.get("status", 1)),
        created_at=now,
        updated_at=now,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model


def update_model(db: Session, model_id: int, data: dict[str, Any]) -> ModelRegistry:
    model = db.get(ModelRegistry, model_id)
    if model is None:
        raise not_found("模型不存在")
    for field in (
        "display_name",
        "description",
        "capabilities",
        "scenes",
        "is_visible",
        "sort_order",
        "status",
        "provider_id",
    ):
        if field in data:
            value = data[field]
            if field in ("is_visible", "sort_order", "status", "provider_id"):
                if value is None:
                    raise param_error(f"{field} 不能为空")
                value = int(value)
            setattr(model, field, value)
    model.updated_at = datetime.now()
    db.commit()
    db.refresh(model)
    return model


def offline_model(db: Session, model_id: int) -> ModelRegistry:
    """下线而非物理删除：tasks / assets 里都有 model_id 外键引用。"""
    model = db.get(ModelRegistry, model_id)
    if model is None:
        raise not_found("模型不存在")
    model.status = 0
    model.is_visible = 0
    model.updated_at = datetime.now()
    db.commit()
    db.refresh(model)
    return model


# ---------------------------------------------------------------- 通道


def list_channels(db: Session, model_id: int) -> list[dict[str, Any]]:
    rows = list(
        db.execute(
            select(ModelChannel, ModelProvider)
            .join(ModelProvider, ModelProvider.id == ModelChannel.provider_id)
            .where(ModelChannel.model_id == model_id)
            .order_by(ModelChannel.priority, ModelChannel.id)
        ).all()
    )
    return [
        {
            "id": c.id,
            "model_id": c.model_id,
            "provider_id": c.provider_id,
            "provider_key": p.provider_key,
            "channel_type": c.channel_type,
            "provider_model_name": c.provider_model_name,
            "priority": c.priority,
            "weight": c.weight,
            "config": c.config or {},
            "status": c.status,
        }
        for c, p in rows
    ]


def create_channel(db: Session, data: dict[str, Any]) -> ModelChannel:
    for key in ("model_id", "provider_id", "provider_model_name"):
        if not data.get(key):
            raise param_error(f"{key} 必填")
    now = datetime.now()
    channel = ModelChannel(
        model_id=int(data["model_id"]),
        provider_id=int(data["provider_id"]),
        channel_type=data.get("channel_type") or "official",
        provider_model_name=data["provider_model_name"],
        priority=int(data.get("priority", 100)),
        weight=int(data.get("weight", 100)),
        config=data.get("config") or {},
        status=int(data.get("status", 1)),
        created_at=now,
        updated_at=now,
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel


def update_channel(db: Session, channel_id: int, data: dict[str, Any]) -> ModelChannel:
    channel = db.get(ModelChannel, channel_id)
    if channel is None:
        raise not_found("通道不存在")
    for field in ("channel_type", "provider_model_name", "priority", "weight", "config", "status"):
        if field in data:
            value = data[field]
            if field in ("priority", "weight", "status"):
                if value is None:
                    raise param_error(f"{field} 不能为空")
                value = int(value)
            setattr(channel, field, value)
    channel.updated_at = datetime.now()
    db.commit()
    db.refresh(channel)
    return channel


def offline_channel(db: Session, channel_id: int) -> ModelChannel:
    channel = db.get(ModelChannel, channel_id)
    if channel is None:
        raise not_found("通道不存在")
    channel.status = 0
    channel.updated_at = datetime.now()
    db.commit()
    db.refresh(channel)
    return channel


# ---------------------------------------------------------------- 计价


def _pricing_dict(p: ModelPricing) -> dict[str, Any]:
    return {
        "id": p.id,
        "model_id": p.model_id,
        "billing_mode": p.billing_mode,
        "unit_points": p.unit_points,
        "min_points": p.min_points,
        "max_points": p.max_points,
        "rounding": p.rounding,
        "formula": p.formula or {},
        "cost_fen": p.cost_fen,
        "cost_formula": p.cost_formula,
        "effective_from": p.effective_from.isoformat() if p.effective_from else None,
        "effective_to": p.effective_to.isoformat() if p.effective_to else None,
        "status": p.status,
    }


def list_pricing(db: Session, model_id: int | None = None) -> list[ModelPricing]:
    stmt = select(ModelPricing)
    if model_id:
        stmt = stmt.where(ModelPricing.model_id == model_id)
    return list(db.execute(stmt.order_by(ModelPricing.model_id, ModelPricing.id)).scalars())


def _snapshot(p: ModelPricing) -> dict[str, Any]:
    return {
        "unit_points": p.unit_points,
        "min_points": p.min_points,
        "max_points": p.max_points,
        "rounding": p.rounding,
        "formula": p.formula,
        "cost_fen": p.cost_fen,
        "cost_formula": p.cost_formula,
        "status": p.status,
        "effective_from": p.effective_from.isoformat() if p.effective_from else None,
        "effective_to": p.effective_to.isoformat() if p.effective_to else None,
    }


def create_pricing(
    db: Session, data: dict[str, Any], *, operator_id: int, reason: str | None
) -> ModelPricing:
    if not data.get("model_id"):
        raise param_error("model_id 必填")
    now = datetime.now()
    p = ModelPricing(
        model_id=int(data["model_id"]),
        billing_mode=data.get("billing_mode") or "per_task",
        unit_points=int(data["unit_points"]) if data.get("unit_points") is not None else 1,
        min_points=int(data["min_points"]) if data.get("min_points") is not None else 1,
        max_points=int(data["max_points"]) if data.get("max_points") is not None else None,
        rounding=data.get("rounding") or "ceil",
        formula=data.get("formula") or {},
        cost_fen=int(data["cost_fen"]) if data.get("cost_fen") is not None else 0,
        cost_formula=data.get("cost_formula"),
        effective_from=data.get("effective_from"),
        effective_to=data.get("effective_to"),
        status=int(data["status"]) if data.get("status") is not None else 1,
        updated_by=operator_id,
        created_at=now,
        updated_at=now,
    )
    db.add(p)
    db.flush()
    db.add(
        ModelPricingHistory(
            pricing_id=p.id,
            model_id=p.model_id,
            before={},
            after=_snapshot(p),
            operator_id=operator_id,
            reason=reason,
            created_at=now,
        )
    )
    db.commit()
    db.refresh(p)
    return p


def update_pricing(
    db: Session, pricing_id: int, data: dict[str, Any], *, operator_id: int, reason: str | None
) -> ModelPricing:
    p = db.get(ModelPricing, pricing_id)
    if p is None:
        raise not_found("计价规则不存在")
    before = _snapshot(p)
    # 只有 max_points / cost_formula / effective_from / effective_to 允许显式置空
    nullable = {"max_points", "cost_formula", "effective_from", "effective_to"}
    for field in (
        "billing_mode",
        "unit_points",
        "min_points",
        "max_points",
        "rounding",
        "formula",
        "cost_fen",
        "cost_formula",
        "effective_from",
        "effective_to",
        "status",
    ):
        if field not in data:
            continue
        value = data[field]
        if value is None and field not in nullable:
            raise param_error(f"{field} 不能为空")
        if field in ("unit_points", "min_points", "max_points", "cost_fen", "status") and value is not None:
            value = int(value)
        setattr(p, field, value)
    p.updated_by = operator_id
    p.updated_at = datetime.now()
    db.flush()
    db.add(
        ModelPricingHistory(
            pricing_id=p.id,
            model_id=p.model_id,
            before=before,
            after=_snapshot(p),
            operator_id=operator_id,
            reason=reason,
            created_at=datetime.now(),
        )
    )
    db.commit()
    db.refresh(p)
    return p


def pricing_history(db: Session, pricing_id: int) -> list[dict[str, Any]]:
    rows = list(
        db.execute(
            select(ModelPricingHistory)
            .where(ModelPricingHistory.pricing_id == pricing_id)
            .order_by(ModelPricingHistory.id.desc())
        ).scalars()
    )
    return [
        {
            "id": r.id,
            "before": r.before,
            "after": r.after,
            "operator_id": r.operator_id,
            "reason": r.reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
