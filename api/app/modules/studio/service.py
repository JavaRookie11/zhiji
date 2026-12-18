"""工坊 M1：生成记录、删除、下载、素材上传、Seedance 合规校验。"""

from __future__ import annotations

import hashlib
import struct
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config_store import get_config_int
from app.core.errors import PRECONDITION_FAILED, AppError, not_found, param_error
from app.core.ids import gen_file_no
from app.models.entities import Asset, File, ModelRegistry, Task, User

ALLOWED_EXT = {
    "image": {"png", "jpg", "jpeg", "webp", "bmp"},
    "video": {"mp4", "mov", "avi"},
    "audio": {"mp3", "wav", "m4a", "aac"},
}
DEFAULT_MAX_MB = {"image": 30, "video": 2048, "audio": 50}
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "static" / "uploads"

SEEDANCE_FORMATS = {"jpeg", "jpg", "png", "webp", "bmp"}
SEEDANCE_MAX_BYTES = 30 * 1024 * 1024


def image_dimensions(data: bytes) -> tuple[int, int] | None:
    """从文件头解析图片宽高（png / jpeg / bmp / webp），解析不了返回 None。

    不引入 Pillow：上传校验只需要宽高，文件头足够，失败时由调用方按「未知」处理。
    """
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
            w, h = struct.unpack(">II", data[16:24])
            return int(w), int(h)

        if data[:2] == b"BM" and len(data) >= 26:
            header = struct.unpack("<I", data[14:18])[0]
            if header >= 40:
                w, h = struct.unpack("<ii", data[18:26])
                return abs(int(w)), abs(int(h))
            w, h = struct.unpack("<HH", data[18:22])
            return int(w), int(h)

        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8 " and len(data) >= 30:
                w, h = struct.unpack("<HH", data[26:30])
                return int(w & 0x3FFF), int(h & 0x3FFF)
            if chunk == b"VP8L" and len(data) >= 25:
                bits = struct.unpack("<I", data[21:25])[0]
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if chunk == b"VP8X" and len(data) >= 30:
                w = int.from_bytes(data[24:27], "little") + 1
                h = int.from_bytes(data[27:30], "little") + 1
                return w, h

        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
                if marker in (
                    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF
                ):
                    h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                    return int(w), int(h)
                i += 2 + seg_len
    except Exception:  # noqa: BLE001
        return None
    return None


def resolve_reference_assets(
    db: Session, user: User, asset_ids: list[int] | None, *, expected_type: str = "image"
) -> list[dict[str, Any]]:
    """把前端传来的素材 id 解析成可传给模型的素材信息。

    校验：属于当前用户、未删除、类型匹配、不重复。素材本身不会被修改。
    """
    ids = [int(i) for i in (asset_ids or [])]
    if not ids:
        return []
    if len(set(ids)) != len(ids):
        raise param_error("参考素材不能重复")

    rows = list(
        db.execute(
            select(Asset).where(
                Asset.id.in_(ids), Asset.user_id == user.id, Asset.is_deleted == 0
            )
        ).scalars()
    )
    by_id = {a.id: a for a in rows}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise not_found(f"参考素材不存在：{missing}")

    out: list[dict[str, Any]] = []
    for i in ids:
        a = by_id[i]
        if a.asset_type != expected_type:
            raise param_error(f"素材 {i} 的类型是 {a.asset_type}，这里需要 {expected_type}")
        out.append(
            {
                "asset_id": a.id,
                "url": a.url,
                "thumbnail_url": a.thumbnail_url,
                "width": a.width,
                "height": a.height,
                "size_bytes": a.size_bytes,
            }
        )
    return out


# ---------------------------------------------------------------- 生成记录


def _record(task: Task, model: ModelRegistry | None) -> dict[str, Any]:
    params = task.params or {}
    return {
        "task_no": task.task_no,
        "status": task.status,
        "prompt": params.get("prompt"),
        "model_key": model.model_key if model else None,
        "model_name": model.display_name if model else None,
        "params": params,
        "estimated_points": task.estimated_points,
        "actual_points": task.actual_points,
        "assets": (task.result or {}).get("assets", []),
        "error": {"code": task.error_code, "message": task.error_msg} if task.error_code else None,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }


def list_records(
    db: Session,
    user: User,
    biz_type: str,
    *,
    q: str | None = None,
    cursor: int | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    stmt = (
        select(Task, ModelRegistry)
        .join(ModelRegistry, ModelRegistry.id == Task.model_id, isouter=True)
        .where(
            Task.user_id == user.id,
            Task.biz_type == biz_type,
            Task.deleted_at.is_(None),
        )
    )
    if q:
        stmt = stmt.where(Task.params["prompt"].as_string().like(f"%{q}%"))
    if cursor:
        stmt = stmt.where(Task.id < cursor)
    rows = list(db.execute(stmt.order_by(Task.id.desc()).limit(limit + 1)).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    return {
        "items": [_record(t, m) for t, m in rows],
        "next_cursor": rows[-1][0].id if (has_more and rows) else None,
    }


def delete_record(db: Session, user: User, task_no: str) -> None:
    task = db.execute(
        select(Task).where(Task.task_no == task_no, Task.user_id == user.id)
    ).scalar_one_or_none()
    if task is None or task.deleted_at is not None:
        raise not_found("记录不存在")
    if task.status in ("pending", "running"):
        raise AppError(PRECONDITION_FAILED, "任务进行中，请先取消再删除", http_status=409)
    now = datetime.now()
    task.deleted_at = now
    db.execute(
        update(Asset)
        .where(Asset.task_id == task.id, Asset.user_id == user.id)
        .values(is_deleted=1, updated_at=now)
    )
    db.commit()


# ---------------------------------------------------------------- 下载


def asset_download(db: Session, user: User, asset_id: int, expected_type: str) -> dict[str, Any]:
    asset = db.execute(
        select(Asset).where(
            Asset.id == asset_id, Asset.user_id == user.id, Asset.is_deleted == 0
        )
    ).scalar_one_or_none()
    if asset is None or asset.asset_type != expected_type:
        raise not_found("素材不存在")
    # M1：素材落在本地 /static，地址长期有效；接 COS 后这里改成签发 2 小时有效期的签名 URL
    # 文件名补扩展名：生成素材的 name 为空，下载时前端不用再猜后缀
    filename = asset.name or f"{asset.asset_type}-{asset.id}"
    source = asset.storage_key or asset.url or ""
    ext = source.rsplit(".", 1)[-1].lower() if "." in source else ""
    if ext and not filename.lower().endswith("." + ext):
        filename = f"{filename}.{ext}"
    return {
        "asset_id": asset.id,
        "url": asset.url,
        "thumbnail_url": asset.thumbnail_url,
        "filename": filename,
        # 本地 /static 长期有效；接 COS 后这里改成签发 2 小时有效期的签名 URL
        "expires_at": None,
    }


# ---------------------------------------------------------------- 上传


async def save_upload(
    db: Session, user: User, upload: UploadFile, *, asset_type: str, purpose: str
) -> dict[str, Any]:
    if asset_type not in ALLOWED_EXT:
        raise param_error(f"不支持的素材类型：{asset_type}")
    filename = upload.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXT[asset_type]:
        raise param_error(
            f"不支持的格式 .{ext}，允许：{', '.join(sorted(ALLOWED_EXT[asset_type]))}"
        )

    max_mb = get_config_int(
        db, f"upload_max_{asset_type}_mb", DEFAULT_MAX_MB[asset_type]
    )
    data = await upload.read()
    if not data:
        raise param_error("文件内容为空")
    if len(data) > max_mb * 1024 * 1024:
        raise param_error(f"文件超过上限 {max_mb}MB")

    now = datetime.now()
    day = now.strftime("%Y%m%d")
    folder = UPLOAD_ROOT / day
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (folder / name).write_bytes(data)
    storage_key = f"uploads/{day}/{name}"
    url = f"/static/{storage_key}"

    f = File(
        file_no=gen_file_no(),
        space_id=0,
        user_id=user.id,
        purpose=purpose,
        original_name=filename[:255] or None,
        mime_type=upload.content_type,
        size_bytes=len(data),
        storage_key=storage_key,
        sha256=hashlib.sha256(data).hexdigest(),
        status="ready",
        created_at=now,
        updated_at=now,
    )
    db.add(f)
    db.flush()

    width = height = None
    if asset_type == "image":
        dims = image_dimensions(data)
        if dims:
            width, height = dims

    asset = Asset(
        space_id=0,
        user_id=user.id,
        source="uploaded",
        asset_type=asset_type,
        file_id=f.id,
        name=filename[:128],
        url=url,
        storage_key=storage_key,
        size_bytes=len(data),
        width=width,
        height=height,
        created_at=now,
        updated_at=now,
    )
    db.add(asset)
    db.commit()
    return {
        "file_no": f.file_no,
        "asset_id": asset.id,
        "url": url,
        "size_bytes": len(data),
        "asset_type": asset_type,
        "format": ext,
        "width": width,
        "height": height,
    }


# ---------------------------------------------------------------- Seedance 素材合规


def check_seedance_compliance(items: list[dict[str, Any]]) -> dict[str, Any]:
    """参考 README §2.4：格式 jpeg/png/webp/bmp、宽高比 (0.4, 2.5)、边长 300–6000px、单张 <30MB。"""
    results = []
    for it in items:
        reasons: list[str] = []
        fmt = str(it.get("format") or "").lower().lstrip(".")
        width, height = it.get("width"), it.get("height")
        size = it.get("size_bytes")

        if fmt not in SEEDANCE_FORMATS:
            reasons.append("格式需为 jpeg / png / webp / bmp")
        if not width or not height:
            reasons.append("缺少宽高信息")
        else:
            if not (300 <= int(width) <= 6000 and 300 <= int(height) <= 6000):
                reasons.append("边长需在 300–6000px 之间")
            ratio = float(width) / float(height)
            if not (0.4 < ratio < 2.5):
                reasons.append("宽高比需在 (0.4, 2.5) 之间")
        if size is None:
            reasons.append("缺少文件大小")
        elif int(size) >= SEEDANCE_MAX_BYTES:
            reasons.append("单张需小于 30MB")

        results.append(
            {
                "asset_id": it.get("asset_id"),
                "url": it.get("url"),
                "passed": not reasons,
                "reasons": reasons,
            }
        )

    return {"items": results, "all_passed": all(r["passed"] for r in results)}
