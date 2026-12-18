"""个人中心服务：头像上传。

头像不进入素材库（assets/files），只更新 users.avatar_url：
素材库是「创作素材」，头像是账号资料，两者生命周期不同。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.errors import param_error
from app.models.entities import User
from app.modules.studio.service import image_dimensions

AVATAR_EXT = {"png", "jpg", "jpeg", "webp"}
AVATAR_MAX_MB = 5
AVATAR_ROOT = Path(__file__).resolve().parents[2] / "static" / "uploads" / "avatar"


async def save_avatar(db: Session, user: User, upload: UploadFile) -> dict[str, Any]:
    filename = upload.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in AVATAR_EXT:
        raise param_error(f"头像仅支持 {' / '.join(sorted(AVATAR_EXT))} 格式")
    data = await upload.read()
    if not data:
        raise param_error("文件内容为空")
    if len(data) > AVATAR_MAX_MB * 1024 * 1024:
        raise param_error(f"头像不能超过 {AVATAR_MAX_MB}MB")

    now = datetime.now()
    day = now.strftime("%Y%m%d")
    folder = AVATAR_ROOT / day
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (folder / name).write_bytes(data)
    url = f"/static/uploads/avatar/{day}/{name}"

    width = height = None
    dims = image_dimensions(data)
    if dims:
        width, height = dims

    user.avatar_url = url
    user.updated_at = now
    db.commit()
    db.refresh(user)
    return {
        "avatar_url": url,
        "width": width,
        "height": height,
        "size_bytes": len(data),
    }
