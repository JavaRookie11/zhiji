"""FastAPI 入口。"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.response import ok, register_exception_handlers
from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.router import packages_router, router as billing_router
from app.modules.canvas.router import router as canvas_router
from app.modules.credits.router import router as credits_router
from app.modules.drama.router import router as drama_router
from app.modules.redraw.router import router as redraw_router
from app.modules.registry.router import router as models_router
from app.modules.studio.router import router as studio_router
from app.modules.tasks.router import router as tasks_router
from app.modules.users.router import router as users_router

app = FastAPI(
    title="AI 短剧创作平台 API",
    version="0.1.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
)

origins = [
    o.strip()
    for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

for r in (
    admin_router,
    auth_router,
    users_router,
    billing_router,
    packages_router,
    credits_router,
    models_router,
    tasks_router,
    studio_router,
    canvas_router,
    drama_router,
    redraw_router,
):
    app.include_router(r, prefix=settings.api_prefix)

static_dir = Path(__file__).parent / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/healthz")
def healthz():
    return ok({"status": "up", "env": settings.env})
