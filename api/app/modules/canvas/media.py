"""画布视频后处理（ffmpeg 本地实现）。

增强 = 2x 超分（lanczos）；去字幕 = 底部条带模糊；重拍 = 轻微推近 + 重编码。
都是本地演示实现，不消耗积分；真实超分 / 字幕识别仍需接模型服务。
"""

from __future__ import annotations

import shutil
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found, param_error
from app.models.entities import Asset, User
from app.modules.canvas.imaging import STATIC_DIR, asset_to_dict

DERIVED_ROOT = STATIC_DIR / "uploads" / "derived"
MAX_INPUT_BYTES = 300 * 1024 * 1024
TIMEOUT_SECONDS = 240

OPERATION_LABELS = {
    "enhance": "视频增强",
    "subtitle-erase": "去字幕",
    "remake": "片段重拍",
}


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise AppError(50001, "服务器未安装 ffmpeg，视频后处理不可用", http_status=503)
    return exe


def _get_video_asset(db: Session, user: User, asset_id: int) -> Asset:
    asset = db.execute(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.user_id == user.id,
            Asset.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if asset is None:
        raise not_found("素材不存在")
    if asset.asset_type != "video":
        raise param_error("只能处理视频素材")
    return asset


def _local_path(url: str) -> Path:
    if not url.startswith("/static/"):
        raise param_error("素材不是本地文件，暂不支持处理")
    path = (STATIC_DIR / url[len("/static/") :]).resolve()
    if not str(path).startswith(str(STATIC_DIR.resolve())):
        raise param_error("素材路径非法")
    if not path.exists():
        raise param_error("素材文件不存在")
    return path


def _run(args: list[str]) -> None:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AppError(50001, "视频处理超时（>4 分钟）", http_status=504) from exc
    if proc.returncode != 0:
        detail = (proc.stderr or b"").decode("utf-8", "ignore")[-400:]
        raise AppError(50001, "视频处理失败", http_status=502, data={"detail": detail})


def _filter_args(operation: str, params: dict[str, Any]) -> list[str]:
    if operation == "enhance":
        scale = int(params.get("scale") or 2)
        if scale not in (2, 4):
            raise param_error("增强倍数只支持 2x / 4x")
        return ["-vf", f"scale=iw*{scale}:ih*{scale}:flags=lanczos"]
    if operation == "subtitle-erase":
        ratio = float(params.get("ratio") or 0.12)
        ratio = max(0.05, min(0.3, ratio))
        blur = max(1, min(int(params.get("blur") or 8), 8))
        band = f"trunc(ih*{ratio}/2)*2"
        y_ratio = 1 - ratio
        graph = (
            f"[0:v]crop=iw:{band}:0:ih-{band},boxblur={blur}:2[b];"
            f"[0:v][b]overlay=0:main_h*{y_ratio}[v]"
        )
        return ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]
    if operation == "remake":
        zoom = float(params.get("zoom") or 1.04)
        zoom = max(1.0, min(1.2, zoom))
        return ["-vf", f"scale=iw*{zoom}:ih*{zoom},crop=iw/{zoom}:ih/{zoom}"]
    raise param_error(f"不支持的视频处理：{operation}")


def process(
    db: Session,
    user: User,
    *,
    asset_id: int,
    operation: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if operation not in OPERATION_LABELS:
        raise param_error(f"不支持的视频处理：{operation}")
    source = _get_video_asset(db, user, asset_id)
    src = _local_path(source.url)
    if src.stat().st_size > MAX_INPUT_BYTES:
        raise param_error("视频过大（>300MB），暂不支持处理")

    now = datetime.now()
    day = now.strftime("%Y%m%d")
    folder = DERIVED_ROOT / day
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    out_path = folder / f"{token}.mp4"
    thumb_path = folder / f"{token}.jpg"

    _run(
        [
            _ffmpeg(),
            "-y",
            "-i",
            str(src),
            *_filter_args(operation, params or {}),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
    )
    # 缩略图取第 0.5 秒；失败不影响主流程
    subprocess.run(
        [
            _ffmpeg(),
            "-y",
            "-ss",
            "0.5",
            "-i",
            str(out_path),
            "-frames:v",
            "1",
            str(thumb_path),
        ],
        capture_output=True,
        timeout=60,
        check=False,
    )

    url = f"/static/uploads/derived/{day}/{out_path.name}"
    thumb_url = (
        f"/static/uploads/derived/{day}/{thumb_path.name}" if thumb_path.exists() else None
    )
    asset = Asset(
        space_id=0,
        user_id=user.id,
        source="derived",
        asset_type="video",
        name=f"{OPERATION_LABELS[operation]} · {source.name or source.id}",
        url=url,
        thumbnail_url=thumb_url,
        size_bytes=out_path.stat().st_size,
        duration_ms=source.duration_ms,
        params={"source_asset_id": source.id, "operation": operation},
        created_at=now,
        updated_at=now,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {"operation": operation, "assets": [asset_to_dict(asset)]}
