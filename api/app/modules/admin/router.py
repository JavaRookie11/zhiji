from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel

from app.core.response import ok
from app.modules.admin import deps, service

router = APIRouter(tags=["admin"])

WRITE_ROLES = {"super_admin", "operator"}


def _ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


class AdminLoginIn(BaseModel):
    username: str
    password: str


class ModelIn(BaseModel):
    model_key: str
    provider_id: int
    capability: str
    display_name: str | None = None
    description: str | None = None
    capabilities: dict[str, Any] | None = None
    scenes: list[str] | None = None
    is_visible: int | None = None
    sort_order: int | None = None
    status: int | None = None


class ChannelIn(BaseModel):
    model_id: int
    provider_id: int
    provider_model_name: str
    channel_type: str | None = None
    priority: int | None = None
    weight: int | None = None
    config: dict[str, Any] | None = None
    status: int | None = None


class ModelPatchIn(BaseModel):
    """PATCH 只带要改的字段；model_key / capability 建库后不可改，不在入参里。"""

    provider_id: int | None = None
    display_name: str | None = None
    description: str | None = None
    capabilities: dict[str, Any] | None = None
    scenes: list[str] | None = None
    is_visible: int | None = None
    sort_order: int | None = None
    status: int | None = None


class ChannelPatchIn(BaseModel):
    """PATCH 只带要改的字段；model_id / provider_id 不可改，不在入参里。"""

    channel_type: str | None = None
    provider_model_name: str | None = None
    priority: int | None = None
    weight: int | None = None
    config: dict[str, Any] | None = None
    status: int | None = None


class PricingIn(BaseModel):
    model_id: int | None = None  # 创建时必填，PATCH 时忽略
    billing_mode: str | None = None
    unit_points: int | None = None
    min_points: int | None = None
    max_points: int | None = None
    rounding: str | None = None
    formula: dict[str, Any] | None = None
    cost_fen: int | None = None
    cost_formula: dict[str, Any] | None = None
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    status: int | None = None
    reason: str | None = None


# ------------------------------------------------------------ 登录


@router.post("/admin/auth/login")
def admin_login(body: AdminLoginIn, request: Request, db: deps.DbSession):
    return ok(
        deps.login(
            db,
            username=body.username,
            password=body.password,
            ip=_ip(request),
            ua=request.headers.get("user-agent"),
        )
    )


@router.post("/admin/auth/logout")
def admin_logout(
    db: deps.DbSession, authorization: Annotated[str | None, Header()] = None
):
    if authorization and authorization.lower().startswith("bearer "):
        deps.logout(db, authorization.split(" ", 1)[1].strip())
    return ok()


@router.get("/admin/me")
def admin_me(admin: deps.CurrentAdmin):
    return ok(
        {
            "id": admin.id,
            "username": admin.username,
            "display_name": admin.display_name,
            "role": admin.role,
        }
    )


# ------------------------------------------------------------ 模型


@router.get("/admin/providers")
def providers_list(db: deps.DbSession, admin: deps.CurrentAdmin):
    return ok(service.list_providers(db))


@router.get("/admin/models")
def models_list(db: deps.DbSession, admin: deps.CurrentAdmin, capability: str | None = None):
    return ok(service.list_models(db, capability=capability))


@router.post("/admin/models")
def model_create(body: ModelIn, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin):
    deps.require_roles(admin, WRITE_ROLES)
    model = service.create_model(db, body.model_dump(exclude_none=True))
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="model_create",
        target_type="model",
        target_id=model.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
        detail={"model_key": model.model_key},
    )
    db.commit()
    return ok({"id": model.id, "model_key": model.model_key})


@router.patch("/admin/models/{model_id}")
def model_update(
    model_id: int, body: ModelPatchIn, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin
):
    deps.require_roles(admin, WRITE_ROLES)
    data = body.model_dump(exclude_unset=True)
    model = service.update_model(db, model_id, data)
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="model_update",
        target_type="model",
        target_id=model.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
        detail=data,
    )
    db.commit()
    return ok({"id": model.id, "status": model.status, "is_visible": bool(model.is_visible)})


@router.delete("/admin/models/{model_id}")
def model_offline(model_id: int, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin):
    deps.require_roles(admin, WRITE_ROLES)
    model = service.offline_model(db, model_id)
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="model_offline",
        target_type="model",
        target_id=model.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
    )
    db.commit()
    return ok({"id": model.id, "status": model.status})


# ------------------------------------------------------------ 通道


@router.get("/admin/model-channels")
def channels_list(db: deps.DbSession, admin: deps.CurrentAdmin, model_id: int):
    return ok(service.list_channels(db, model_id))


@router.post("/admin/model-channels")
def channel_create(body: ChannelIn, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin):
    deps.require_roles(admin, WRITE_ROLES)
    channel = service.create_channel(db, body.model_dump(exclude_none=True))
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="channel_create",
        target_type="model_channel",
        target_id=channel.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
        detail={"model_id": channel.model_id, "provider_id": channel.provider_id},
    )
    db.commit()
    return ok({"id": channel.id})


@router.patch("/admin/model-channels/{channel_id}")
def channel_update(
    channel_id: int, body: ChannelPatchIn, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin
):
    deps.require_roles(admin, WRITE_ROLES)
    data = body.model_dump(exclude_unset=True)
    channel = service.update_channel(db, channel_id, data)
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="channel_update",
        target_type="model_channel",
        target_id=channel.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
        detail=data,
    )
    db.commit()
    return ok({"id": channel.id, "status": channel.status})


@router.delete("/admin/model-channels/{channel_id}")
def channel_offline(
    channel_id: int, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin
):
    deps.require_roles(admin, WRITE_ROLES)
    channel = service.offline_channel(db, channel_id)
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="channel_offline",
        target_type="model_channel",
        target_id=channel.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
    )
    db.commit()
    return ok({"id": channel.id, "status": channel.status})


# ------------------------------------------------------------ 计价


@router.get("/admin/model-pricing")
def pricing_list(db: deps.DbSession, admin: deps.CurrentAdmin, model_id: int | None = None):
    return ok([service._pricing_dict(p) for p in service.list_pricing(db, model_id)])


@router.post("/admin/model-pricing")
def pricing_create(body: PricingIn, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin):
    deps.require_roles(admin, WRITE_ROLES)
    data = body.model_dump(exclude_unset=True, exclude={"reason"})
    pricing = service.create_pricing(db, data, operator_id=admin.id, reason=body.reason)
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="pricing_create",
        target_type="model_pricing",
        target_id=pricing.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
        detail={"model_id": pricing.model_id, "reason": body.reason},
    )
    db.commit()
    return ok(service._pricing_dict(pricing))


@router.patch("/admin/model-pricing/{pricing_id}")
def pricing_update(
    pricing_id: int, body: PricingIn, request: Request, db: deps.DbSession, admin: deps.CurrentAdmin
):
    deps.require_roles(admin, WRITE_ROLES)
    data = body.model_dump(exclude_unset=True, exclude={"model_id", "reason"})
    pricing = service.update_pricing(
        db, pricing_id, data, operator_id=admin.id, reason=body.reason
    )
    deps.write_audit(
        db,
        admin_id=admin.id,
        action="pricing_update",
        target_type="model_pricing",
        target_id=pricing.id,
        ip=_ip(request),
        ua=request.headers.get("user-agent"),
        detail={"model_id": pricing.model_id, "changed": list(data.keys()), "reason": body.reason},
    )
    db.commit()
    return ok(service._pricing_dict(pricing))


@router.get("/admin/model-pricing/{pricing_id}/history")
def pricing_history(pricing_id: int, db: deps.DbSession, admin: deps.CurrentAdmin):
    return ok(service.pricing_history(db, pricing_id))
