from __future__ import annotations

from fastapi import APIRouter

from app.core.deps import DbSession
from app.core.response import ok
from app.modules.registry import service as registry

router = APIRouter(tags=["models"])


@router.get("/models")
def list_models(db: DbSession, capability: str | None = None, scene: str | None = None):
    rows = registry.list_models(db, capability=capability, scene=scene)
    out = []
    for m in rows:
        pricing = None
        try:
            pricing = registry.get_pricing(db, m.id)
        except Exception:  # noqa: BLE001
            pass
        out.append(registry.model_to_dict(m, pricing))
    return ok(out)
