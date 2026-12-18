"""一键成片（M4）：项目 / 剧本解析 / 资产 / 分镜 / 镜头生成 / 时间线 / 导出。

本版是「可跑通的同步编排」：
- 剧本解析 → 分集 / 分场 / 分镜（确定性切分，不依赖真实 LLM）
- 镜头生成走统一任务系统（mock 网关返回视频），成功后自动写回镜头版本
- 时间线按镜头顺序组装，导出用 ffmpeg concat
完整的 Celery DAG / 审阅卡点 / 单点重试留在后续迭代，接口形状已按方案预留。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found, param_error
from app.models.entities import (
    Asset,
    DramaAsset,
    DramaEpisode,
    DramaExport,
    DramaPipelineRun,
    DramaPipelineStep,
    DramaProject,
    DramaScene,
    DramaShot,
    DramaShotVersion,
    DramaTimeline,
    ModelRegistry,
    Task,
    User,
)
from app.modules.canvas.imaging import STATIC_DIR
from app.modules.registry import service as registry
from app.modules.studio import service as studio
from app.modules.tasks import service as tasks

STYLES = {"realistic": "仿真人", "3d": "3D 动漫", "2.5d": "2.5D 动漫", "2d": "2D 动漫"}
ASPECTS = {"9:16", "16:9"}
DURATION_MODES = {"per_1000_words", "per_episode", "auto", "ai_decide"}
ASSET_TYPES = {"character": "角色", "prop": "道具", "scene": "场景"}
MAX_EPISODES = 50
MAX_SHOTS_PER_EPISODE = 60
DERIVED_ROOT = STATIC_DIR / "uploads" / "derived" / "drama"

EPISODE_RE = re.compile(
    r"^\s*(第[0-9一二三四五六七八九十百]+集|第[0-9]+章|EP?\s*[0-9]+)[^\n]*", re.I | re.M
)
SENTENCE_RE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?")
TAG_RE = re.compile(r"[\s\u3000]+")


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _now() -> datetime:
    return datetime.now()


# ---------------------------------------------------------------- 项目


def project_to_dict(p: DramaProject, *, counts: dict[str, int] | None = None) -> dict[str, Any]:
    data = {
        "id": p.id,
        "name": p.name,
        "style": p.style,
        "style_label": STYLES.get(p.style, p.style),
        "aspect_ratio": p.aspect_ratio,
        "duration_mode": p.duration_mode,
        "duration_value": p.duration_value,
        "max_shot_seconds": p.max_shot_seconds,
        "default_video_model_id": p.default_video_model_id,
        "default_resolution": p.default_resolution,
        "script_source": p.script_source,
        "episode_range": p.episode_range,
        "world_name": p.world_name,
        "world_desc": p.world_desc,
        "style_ref": p.style_ref,
        "cover_url": p.cover_url,
        "status": p.status,
        "created_at": _iso(p.created_at),
        "updated_at": _iso(p.updated_at),
    }
    if counts is not None:
        data.update(counts)
    return data


def get_project(db: Session, user: User, project_id: int) -> DramaProject:
    project = db.execute(
        select(DramaProject).where(
            DramaProject.id == project_id,
            DramaProject.user_id == user.id,
            DramaProject.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if project is None:
        raise not_found("项目不存在")
    return project


def _project_counts(db: Session, project_id: int) -> dict[str, int]:
    episodes = db.execute(
        select(func.count()).select_from(DramaEpisode).where(
            DramaEpisode.project_id == project_id, DramaEpisode.is_deleted == 0
        )
    ).scalar_one()
    shots = db.execute(
        select(func.count()).select_from(DramaShot).where(DramaShot.project_id == project_id)
    ).scalar_one()
    done_shots = db.execute(
        select(func.count()).select_from(DramaShot).where(
            DramaShot.project_id == project_id, DramaShot.status == "done"
        )
    ).scalar_one()
    exports = db.execute(
        select(func.count()).select_from(DramaExport).where(
            DramaExport.project_id == project_id, DramaExport.status == "succeeded"
        )
    ).scalar_one()
    return {
        "episode_count": int(episodes),
        "shot_count": int(shots),
        "done_shot_count": int(done_shots),
        "export_count": int(exports),
    }


def list_projects(
    db: Session, user: User, *, keyword: str | None = None, page: int = 1, page_size: int = 20
) -> dict[str, Any]:
    stmt = select(DramaProject).where(
        DramaProject.user_id == user.id, DramaProject.is_deleted == 0
    )
    if keyword:
        stmt = stmt.where(DramaProject.name.like(f"%{keyword.strip()}%"))
    rows = list(
        db.execute(
            stmt.order_by(DramaProject.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars()
    )
    total = db.execute(
        select(func.count())
        .select_from(DramaProject)
        .where(DramaProject.user_id == user.id, DramaProject.is_deleted == 0)
    ).scalar_one()
    return {
        "items": [project_to_dict(p, counts=_project_counts(db, p.id)) for p in rows],
        "page": page,
        "page_size": page_size,
        "total": int(total),
    }


def create_project(db: Session, user: User, body: dict[str, Any]) -> DramaProject:
    name = str(body.get("name") or "").strip()
    if not (1 <= len(name) <= 40):
        raise param_error("项目名称需为 1–40 字")
    style = str(body.get("style") or "realistic")
    if style not in STYLES:
        raise param_error("项目风格不合法")
    aspect = str(body.get("aspect_ratio") or "9:16")
    if aspect not in ASPECTS:
        raise param_error("画面比例只能是 9:16 或 16:9")
    duration_mode = str(body.get("duration_mode") or "auto")
    if duration_mode not in DURATION_MODES:
        raise param_error("时长控制方式不合法")
    now = _now()
    project = DramaProject(
        space_id=0,
        user_id=user.id,
        name=name,
        style=style,
        aspect_ratio=aspect,
        duration_mode=duration_mode,
        duration_value=int(body["duration_value"]) if body.get("duration_value") else None,
        max_shot_seconds=max(1, min(30, int(body.get("max_shot_seconds") or 30))),
        default_video_model_id=body.get("default_video_model_id"),
        default_resolution=str(body.get("default_resolution") or "720P"),
        script_source=str(body.get("script_source") or "upload"),
        episode_range=body.get("episode_range"),
        world_name=body.get("world_name"),
        world_desc=body.get("world_desc"),
        style_ref=body.get("style_ref"),
        status="draft",
        is_deleted=0,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def patch_project(db: Session, user: User, project_id: int, body: dict[str, Any]) -> DramaProject:
    project = get_project(db, user, project_id)
    for key in ("name", "world_name", "world_desc", "style_ref", "cover_url", "episode_range"):
        if key in body:
            value = body[key]
            if key == "name":
                value = str(value or "").strip()
                if not (1 <= len(value) <= 40):
                    raise param_error("项目名称需为 1–40 字")
            setattr(project, key, value)
    if "style" in body and body["style"] in STYLES:
        project.style = body["style"]
    if "aspect_ratio" in body and body["aspect_ratio"] in ASPECTS:
        project.aspect_ratio = body["aspect_ratio"]
    if "default_video_model_id" in body:
        project.default_video_model_id = body["default_video_model_id"]
    if "default_resolution" in body:
        project.default_resolution = str(body["default_resolution"])
    if "max_shot_seconds" in body:
        project.max_shot_seconds = max(1, min(30, int(body["max_shot_seconds"])))
    project.updated_at = _now()
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, user: User, project_id: int) -> None:
    project = get_project(db, user, project_id)
    project.is_deleted = 1
    project.updated_at = _now()
    now = project.updated_at
    db.query(DramaEpisode).filter(DramaEpisode.project_id == project.id).update(
        {"is_deleted": 1, "updated_at": now}
    )
    db.commit()


# ---------------------------------------------------------------- 剧集 / 剧本


def episode_to_dict(e: DramaEpisode) -> dict[str, Any]:
    return {
        "id": e.id,
        "episode_no": e.episode_no,
        "title": e.title,
        "script_text": e.script_text,
        "word_count": e.word_count,
        "review_status": e.review_status,
        "parse_status": e.parse_status,
        "storyboard_status": e.storyboard_status,
        "created_at": _iso(e.created_at),
        "updated_at": _iso(e.updated_at),
    }


def list_episodes(db: Session, user: User, project_id: int) -> list[dict[str, Any]]:
    project = get_project(db, user, project_id)
    rows = db.execute(
        select(DramaEpisode)
        .where(DramaEpisode.project_id == project.id, DramaEpisode.is_deleted == 0)
        .order_by(DramaEpisode.episode_no)
    ).scalars()
    return [episode_to_dict(e) for e in rows]


def _split_episodes(text: str) -> list[tuple[str, str]]:
    text = (text or "").strip()
    if not text:
        raise param_error("剧本内容为空")
    matches = list(EPISODE_RE.finditer(text))
    out: list[tuple[str, str]] = []
    if matches:
        for idx, m in enumerate(matches):
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            title = m.group(0).strip()[:64]
            body = text[start:end].strip()
            if body:
                out.append((title or f"第 {idx + 1} 集", body))
        if not out:
            raise param_error("没有解析出有效的分集内容")
    else:
        out = [("第 1 集", text)]
    if len(out) > MAX_EPISODES:
        raise param_error(f"分集数量超过上限 {MAX_EPISODES}")
    return out


def import_script(
    db: Session, user: User, project_id: int, text: str, *, reset: bool = True
) -> list[DramaEpisode]:
    project = get_project(db, user, project_id)
    existing = list_episodes(db, user, project_id)
    if existing and any(e["review_status"] == "approved" for e in existing):
        raise param_error("已有审阅通过的剧集，请先撤销审阅或新建项目")
    if existing and not reset:
        raise param_error("项目已有剧集，请传 reset=true 覆盖")
    if reset:
        episode_ids = [e["id"] for e in existing]
        if episode_ids:
            db.query(DramaScene).filter(DramaScene.episode_id.in_(episode_ids)).delete(
                synchronize_session=False
            )
            db.query(DramaShot).filter(DramaShot.episode_id.in_(episode_ids)).delete(
                synchronize_session=False
            )
            db.query(DramaEpisode).filter(DramaEpisode.id.in_(episode_ids)).delete(
                synchronize_session=False
            )
    now = _now()
    rows: list[DramaEpisode] = []
    for idx, (title, body) in enumerate(_split_episodes(text), start=1):
        episode = DramaEpisode(
            project_id=project.id,
            episode_no=idx,
            title=title,
            script_text=body,
            word_count=len(TAG_RE.sub("", body)),
            review_status="pending",
            parse_status="pending",
            storyboard_status="pending",
            is_deleted=0,
            created_at=now,
            updated_at=now,
        )
        db.add(episode)
        rows.append(episode)
    project.status = "draft"
    project.updated_at = now
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


def patch_episode(
    db: Session, user: User, project_id: int, episode_id: int, body: dict[str, Any]
) -> DramaEpisode:
    project = get_project(db, user, project_id)
    episode = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id,
            DramaEpisode.project_id == project.id,
            DramaEpisode.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if episode is None:
        raise not_found("剧集不存在")
    if episode.review_status == "approved":
        raise param_error("剧集已审阅通过，请先撤销审阅")
    if "title" in body:
        episode.title = str(body["title"] or "").strip()[:64]
    if "script_text" in body:
        episode.script_text = str(body["script_text"] or "")
        episode.word_count = len(TAG_RE.sub("", episode.script_text))
        episode.parse_status = "pending"
        episode.storyboard_status = "pending"
    episode.updated_at = _now()
    project.updated_at = episode.updated_at
    db.commit()
    db.refresh(episode)
    return episode


def approve_episode(db: Session, user: User, project_id: int, episode_id: int, approved: bool) -> DramaEpisode:
    project = get_project(db, user, project_id)
    episode = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id, DramaEpisode.project_id == project.id
        )
    ).scalar_one_or_none()
    if episode is None:
        raise not_found("剧集不存在")
    episode.review_status = "approved" if approved else "pending"
    episode.updated_at = _now()
    project.status = "review" if approved else "draft"
    project.updated_at = episode.updated_at
    db.commit()
    db.refresh(episode)
    return episode


# ---------------------------------------------------------------- 剧本解析 → 分场 / 分镜


def _style_prompt(project: DramaProject) -> str:
    bits = [f"{STYLES.get(project.style, project.style)}风格", f"{project.aspect_ratio} 画幅"]
    if project.world_name:
        bits.append(f"世界：{project.world_name}")
    if project.world_desc:
        bits.append(project.world_desc[:120])
    if project.style_ref:
        bits.append(f"画风：{project.style_ref[:120]}")
    return "，".join(bits)


def parse_episode(db: Session, project: DramaProject, episode: DramaEpisode) -> dict[str, int]:
    text = (episode.script_text or "").strip()
    if not text:
        raise param_error(f"第 {episode.episode_no} 集剧本为空")
    segments = [s.strip() for s in SENTENCE_RE.findall(text) if len(s.strip()) >= 4]
    if not segments:
        segments = [text[:200]]
    segments = segments[:MAX_SHOTS_PER_EPISODE]
    now = _now()
    db.query(DramaShot).filter(DramaShot.episode_id == episode.id).delete(synchronize_session=False)
    db.query(DramaScene).filter(DramaScene.episode_id == episode.id).delete(synchronize_session=False)
    db.flush()

    base = _style_prompt(project)
    scenes = 0
    shots = 0
    per_scene = 4
    for scene_idx in range(0, len(segments), per_scene):
        chunk = segments[scene_idx : scene_idx + per_scene]
        scene = DramaScene(
            project_id=project.id,
            episode_id=episode.id,
            scene_no=scenes + 1,
            name=f"第 {scenes + 1} 场 · {_scene_name(chunk[0])}",
            script_text="".join(chunk)[:2000],
            confirm_status="pending",
            sort_order=scenes,
            created_at=now,
            updated_at=now,
        )
        db.add(scene)
        db.flush()
        scenes += 1
        for seg in chunk:
            shots += 1
            db.add(
                DramaShot(
                    project_id=project.id,
                    episode_id=episode.id,
                    scene_id=scene.id,
                    sort_order=shots - 1,
                    shot_no=shots,
                    script_text=seg,
                    prompt=f"{base}。镜头：{seg}",
                    video_model_id=project.default_video_model_id,
                    resolution=project.default_resolution,
                    duration_sec=min(project.max_shot_seconds, 5),
                    mode="text",
                    refs=[],
                    extra_refs=[],
                    confirm_status="pending",
                    status="pending",
                    created_at=now,
                    updated_at=now,
                )
            )
    episode.parse_status = "succeeded"
    episode.storyboard_status = "pending"
    episode.updated_at = now
    project.status = "review"
    project.updated_at = now
    db.commit()
    return {"scenes": scenes, "shots": shots}


def _scene_name(segment: str) -> str:
    clean = re.sub(r"[^\w\u4e00-\u9fff]", "", segment)
    return clean[:12] or "场景"


def parse_project(db: Session, user: User, project_id: int, episode_id: int | None = None) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    stmt = select(DramaEpisode).where(
        DramaEpisode.project_id == project.id, DramaEpisode.is_deleted == 0
    )
    if episode_id is not None:
        stmt = stmt.where(DramaEpisode.id == episode_id)
    episodes = list(db.execute(stmt.order_by(DramaEpisode.episode_no)).scalars())
    if not episodes:
        raise param_error("请先导入剧本")
    total_scenes = 0
    total_shots = 0
    for episode in episodes:
        result = parse_episode(db, project, episode)
        total_scenes += result["scenes"]
        total_shots += result["shots"]
    return {"episodes": len(episodes), "scenes": total_scenes, "shots": total_shots}


# ---------------------------------------------------------------- 资产


def asset_to_dict(a: DramaAsset, image_url: str | None = None) -> dict[str, Any]:
    return {
        "id": a.id,
        "asset_type": a.asset_type,
        "type_label": ASSET_TYPES.get(a.asset_type, a.asset_type),
        "name": a.name,
        "description": a.description,
        "prompt": a.prompt,
        "background": a.background,
        "main_image_asset_id": a.main_image_asset_id,
        "main_image_url": image_url,
        "episode_ids": a.episode_ids or [],
        "review_status": a.review_status,
        "status": a.status,
        "created_at": _iso(a.created_at),
    }


def list_assets(db: Session, user: User, project_id: int) -> list[dict[str, Any]]:
    project = get_project(db, user, project_id)
    rows = list(
        db.execute(
            select(DramaAsset)
            .where(DramaAsset.project_id == project.id)
            .order_by(DramaAsset.asset_type, DramaAsset.id)
        ).scalars()
    )
    image_ids = [a.main_image_asset_id for a in rows if a.main_image_asset_id]
    urls: dict[int, str] = {}
    if image_ids:
        for asset in db.execute(select(Asset).where(Asset.id.in_(image_ids))).scalars():
            urls[asset.id] = asset.url
    return [asset_to_dict(a, urls.get(a.main_image_asset_id or 0)) for a in rows]


def asset_detail(db: Session, asset: DramaAsset) -> dict[str, Any]:
    url = None
    if asset.main_image_asset_id:
        row = db.get(Asset, asset.main_image_asset_id)
        url = row.url if row else None
    return asset_to_dict(asset, url)


def create_asset(db: Session, user: User, project_id: int, body: dict[str, Any]) -> DramaAsset:
    project = get_project(db, user, project_id)
    asset_type = str(body.get("asset_type") or "character")
    if asset_type not in ASSET_TYPES:
        raise param_error("资产类型只能是 character / prop / scene")
    name = str(body.get("name") or "").strip()
    if not (1 <= len(name) <= 64):
        raise param_error("资产名称需为 1–64 字")
    image_id = body.get("main_image_asset_id")
    if image_id is not None:
        owned = db.execute(
            select(Asset).where(Asset.id == image_id, Asset.user_id == user.id)
        ).scalar_one_or_none()
        if owned is None:
            raise not_found("形象图素材不存在")
    now = _now()
    asset = DramaAsset(
        project_id=project.id,
        asset_type=asset_type,
        name=name,
        description=body.get("description"),
        prompt=body.get("prompt"),
        background=body.get("background"),
        main_image_asset_id=image_id,
        episode_ids=body.get("episode_ids") or [],
        review_status="confirmed",
        status="ready" if image_id else "pending",
        created_at=now,
        updated_at=now,
    )
    db.add(asset)
    project.updated_at = now
    db.commit()
    db.refresh(asset)
    return asset


def patch_asset(
    db: Session, user: User, project_id: int, asset_id: int, body: dict[str, Any]
) -> DramaAsset:
    project = get_project(db, user, project_id)
    asset = db.execute(
        select(DramaAsset).where(
            DramaAsset.id == asset_id, DramaAsset.project_id == project.id
        )
    ).scalar_one_or_none()
    if asset is None:
        raise not_found("资产不存在")
    for key in ("description", "prompt", "background"):
        if key in body:
            setattr(asset, key, body[key])
    if "name" in body:
        name = str(body["name"] or "").strip()
        if not (1 <= len(name) <= 64):
            raise param_error("资产名称需为 1–64 字")
        asset.name = name
    if "episode_ids" in body:
        asset.episode_ids = body["episode_ids"] or []
    if "main_image_asset_id" in body:
        image_id = body["main_image_asset_id"]
        if image_id is not None:
            owned = db.execute(
                select(Asset).where(Asset.id == image_id, Asset.user_id == user.id)
            ).scalar_one_or_none()
            if owned is None:
                raise not_found("形象图素材不存在")
        asset.main_image_asset_id = image_id
        asset.status = "ready" if image_id else "pending"
    asset.updated_at = _now()
    project.updated_at = asset.updated_at
    db.commit()
    db.refresh(asset)
    return asset


def delete_asset(db: Session, user: User, project_id: int, asset_id: int) -> None:
    project = get_project(db, user, project_id)
    asset = db.execute(
        select(DramaAsset).where(
            DramaAsset.id == asset_id, DramaAsset.project_id == project.id
        )
    ).scalar_one_or_none()
    if asset is None:
        raise not_found("资产不存在")
    db.delete(asset)
    db.commit()


# ---------------------------------------------------------------- 分镜


def _shot_to_dict(shot: DramaShot, versions: list[DramaShotVersion] | None = None) -> dict[str, Any]:
    data = {
        "id": shot.id,
        "scene_id": shot.scene_id,
        "shot_no": shot.shot_no,
        "sort_order": shot.sort_order,
        "script_text": shot.script_text,
        "prompt": shot.prompt,
        "video_model_id": shot.video_model_id,
        "resolution": shot.resolution,
        "duration_sec": shot.duration_sec,
        "mode": shot.mode,
        "refs": shot.refs or [],
        "confirm_status": shot.confirm_status,
        "status": shot.status,
        "updated_at": _iso(shot.updated_at),
    }
    if versions is not None:
        data["versions"] = versions
    return data


def version_to_dict(v: DramaShotVersion, url: str | None = None) -> dict[str, Any]:
    return {
        "id": v.id,
        "shot_id": v.shot_id,
        "task_id": v.task_id,
        "video_asset_id": v.video_asset_id,
        "video_url": url,
        "tag": v.tag,
        "is_selected": bool(v.is_selected),
        "source": v.source,
        "created_at": _iso(v.created_at),
    }


def _versions_for_shots(db: Session, shot_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    if not shot_ids:
        return {}
    rows = list(
        db.execute(
            select(DramaShotVersion)
            .where(DramaShotVersion.shot_id.in_(shot_ids))
            .order_by(DramaShotVersion.id.desc())
        ).scalars()
    )
    asset_ids = [v.video_asset_id for v in rows if v.video_asset_id]
    urls: dict[int, str] = {}
    if asset_ids:
        for asset in db.execute(select(Asset).where(Asset.id.in_(asset_ids))).scalars():
            urls[asset.id] = asset.url
    out: dict[int, list[dict[str, Any]]] = {}
    for v in rows:
        out.setdefault(v.shot_id, []).append(version_to_dict(v, urls.get(v.video_asset_id or 0)))
    return out


def get_storyboard(
    db: Session, user: User, project_id: int, episode_id: int | None = None
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    ep_stmt = select(DramaEpisode).where(
        DramaEpisode.project_id == project.id, DramaEpisode.is_deleted == 0
    )
    if episode_id is not None:
        ep_stmt = ep_stmt.where(DramaEpisode.id == episode_id)
    episodes = list(db.execute(ep_stmt.order_by(DramaEpisode.episode_no)).scalars())
    episode_ids = [e.id for e in episodes]
    scenes = (
        list(
            db.execute(
                select(DramaScene)
                .where(DramaScene.episode_id.in_(episode_ids))
                .order_by(DramaScene.episode_id, DramaScene.sort_order)
            ).scalars()
        )
        if episode_ids
        else []
    )
    shots = (
        list(
            db.execute(
                select(DramaShot)
                .where(DramaShot.episode_id.in_(episode_ids))
                .order_by(DramaShot.episode_id, DramaShot.sort_order)
            ).scalars()
        )
        if episode_ids
        else []
    )
    versions = _versions_for_shots(db, [s.id for s in shots])
    shots_by_scene: dict[int, list[dict[str, Any]]] = {}
    for s in shots:
        shots_by_scene.setdefault(s.scene_id or 0, []).append(
            _shot_to_dict(s, versions.get(s.id, []))
        )
    scenes_by_episode: dict[int, list[dict[str, Any]]] = {}
    for sc in scenes:
        scenes_by_episode.setdefault(sc.episode_id, []).append(
            {
                "id": sc.id,
                "scene_no": sc.scene_no,
                "name": sc.name,
                "script_text": sc.script_text,
                "confirm_status": sc.confirm_status,
                "shots": shots_by_scene.get(sc.id, []),
            }
        )
    return {
        "episodes": [
            {
                **episode_to_dict(e),
                "scenes": scenes_by_episode.get(e.id, []),
            }
            for e in episodes
        ]
    }


def patch_shot(
    db: Session, user: User, project_id: int, shot_id: int, body: dict[str, Any]
) -> DramaShot:
    project = get_project(db, user, project_id)
    shot = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == project.id
        )
    ).scalar_one_or_none()
    if shot is None:
        raise not_found("镜头不存在")
    for key in ("script_text", "prompt"):
        if key in body:
            setattr(shot, key, body[key])
    if "duration_sec" in body and body["duration_sec"] is not None:
        shot.duration_sec = max(1, min(project.max_shot_seconds, int(body["duration_sec"])))
    if "resolution" in body:
        shot.resolution = body["resolution"]
    if "video_model_id" in body:
        shot.video_model_id = body["video_model_id"]
    if "confirm_status" in body and body["confirm_status"] in ("pending", "confirmed"):
        shot.confirm_status = body["confirm_status"]
    if "status" in body and body["status"] in ("pending", "generating", "done", "failed"):
        shot.status = body["status"]
    if "refs" in body and isinstance(body["refs"], list):
        shot.refs = body["refs"]
    shot.updated_at = _now()
    project.updated_at = shot.updated_at
    db.commit()
    db.refresh(shot)
    return shot


def add_shot(db: Session, user: User, project_id: int, body: dict[str, Any]) -> DramaShot:
    project = get_project(db, user, project_id)
    scene_id = body.get("scene_id")
    if not scene_id:
        raise param_error("请指定场景")
    scene = db.execute(
        select(DramaScene).where(
            DramaScene.id == scene_id, DramaScene.project_id == project.id
        )
    ).scalar_one_or_none()
    if scene is None:
        raise not_found("场景不存在")
    max_no = db.execute(
        select(func.max(DramaShot.shot_no)).where(DramaShot.episode_id == scene.episode_id)
    ).scalar_one() or 0
    now = _now()
    shot = DramaShot(
        project_id=project.id,
        episode_id=scene.episode_id,
        scene_id=scene.id,
        sort_order=int(max_no),
        shot_no=int(max_no) + 1,
        script_text=body.get("script_text") or "空白镜头",
        prompt=body.get("prompt") or f"{_style_prompt(project)}。空白镜头",
        video_model_id=project.default_video_model_id,
        resolution=project.default_resolution,
        duration_sec=min(project.max_shot_seconds, 5),
        mode="text",
        refs=[],
        extra_refs=[],
        confirm_status="pending",
        status="pending",
        created_at=now,
        updated_at=now,
    )
    db.add(shot)
    project.updated_at = now
    db.commit()
    db.refresh(shot)
    return shot


def delete_shot(db: Session, user: User, project_id: int, shot_id: int) -> None:
    project = get_project(db, user, project_id)
    shot = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == project.id
        )
    ).scalar_one_or_none()
    if shot is None:
        raise not_found("镜头不存在")
    db.query(DramaShotVersion).filter(DramaShotVersion.shot_id == shot.id).delete(
        synchronize_session=False
    )
    db.delete(shot)
    db.commit()


def approve_storyboard(db: Session, user: User, project_id: int, episode_id: int) -> dict[str, int]:
    project = get_project(db, user, project_id)
    episode = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id, DramaEpisode.project_id == project.id
        )
    ).scalar_one_or_none()
    if episode is None:
        raise not_found("剧集不存在")
    now = _now()
    db.query(DramaScene).filter(DramaScene.episode_id == episode.id).update(
        {"confirm_status": "confirmed", "updated_at": now}
    )
    shots = db.execute(select(DramaShot).where(DramaShot.episode_id == episode.id)).scalars()
    count = 0
    for shot in shots:
        shot.confirm_status = "confirmed"
        shot.updated_at = now
        count += 1
    episode.storyboard_status = "confirmed"
    episode.updated_at = now
    project.status = "producing"
    project.updated_at = now
    db.commit()
    return {"shots": count}


# ---------------------------------------------------------------- 镜头生成


def _video_model(db: Session, project: DramaProject, shot: DramaShot) -> ModelRegistry:
    if shot.video_model_id:
        return registry.get_model(db, shot.video_model_id)
    if project.default_video_model_id:
        return registry.get_model(db, project.default_video_model_id)
    models = registry.list_models(db, capability="text_to_video")
    if not models:
        raise param_error("没有可用的视频模型，请先在后台配置")
    return models[0]


def generate_shot(db: Session, user: User, shot: DramaShot, project: DramaProject) -> dict[str, Any]:
    model = _video_model(db, project, shot)
    caps = model.capabilities or {}
    resolutions = [str(x) for x in (caps.get("resolution_options") or [])]
    resolution = project.default_resolution if project.default_resolution in resolutions else (
        resolutions[0] if resolutions else project.default_resolution
    )
    aspects = [str(x) for x in (caps.get("aspect_ratios") or [])]
    aspect = project.aspect_ratio if project.aspect_ratio in aspects else (
        aspects[0] if aspects else project.aspect_ratio
    )
    durations = [int(x) for x in (caps.get("durations") or []) if str(x).isdigit()]
    want = int(shot.duration_sec or 5)
    duration = want if not durations or want in durations else min(durations, key=lambda x: abs(x - want))

    # 参考图：镜头 refs 里指向的资产形象图
    ref_ids: list[int] = []
    refs = shot.refs or []
    asset_ids = [int(r.get("asset_id")) for r in refs if isinstance(r, dict) and r.get("asset_id")]
    if asset_ids:
        for a in db.execute(
            select(DramaAsset).where(
                DramaAsset.id.in_(asset_ids), DramaAsset.project_id == project.id
            )
        ).scalars():
            if a.main_image_asset_id:
                ref_ids.append(a.main_image_asset_id)
    if shot.station_image_asset_id:
        ref_ids.append(shot.station_image_asset_id)
    resolved_refs = (
        studio.resolve_reference_assets(db, user, ref_ids[:4], expected_type="image")
        if ref_ids
        else []
    )
    params: dict[str, Any] = {
        "prompt": shot.prompt or shot.script_text or "镜头",
        "duration": duration,
        "resolution": resolution,
        "aspect_ratio": aspect,
        "has_audio": False,
        "reference_image_count": len(resolved_refs),
        "drama_shot_id": shot.id,
        "episode_id": shot.episode_id,
    }
    if resolved_refs:
        params["reference_assets"] = resolved_refs
    task, created = tasks.create_task(
        db,
        user=user,
        biz_type="video",
        model_key=model.model_key,
        params=params,
        project_type="drama",
        project_id=project.id,
    )
    shot.status = "generating"
    shot.updated_at = _now()
    project.updated_at = shot.updated_at
    db.commit()
    return {
        "task_no": task.task_no,
        "status": task.status,
        "estimated_points": task.estimated_points,
        "created": created,
        "shot_id": shot.id,
    }


def generate_shot_by_id(
    db: Session, user: User, project_id: int, shot_id: int
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    shot = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == project.id
        )
    ).scalar_one_or_none()
    if shot is None:
        raise not_found("镜头不存在")
    return generate_shot(db, user, shot, project)


def generate_pending_shots(
    db: Session, user: User, project_id: int, *, limit: int = 5, episode_id: int | None = None
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    stmt = select(DramaShot).where(
        DramaShot.project_id == project.id, DramaShot.status.in_(["pending", "failed"])
    )
    if episode_id is not None:
        stmt = stmt.where(DramaShot.episode_id == episode_id)
    shots = list(db.execute(stmt.order_by(DramaShot.sort_order).limit(limit)).scalars())
    created = []
    errors = []
    for shot in shots:
        try:
            result = generate_shot(db, user, shot, project)
            created.append(result)
        except AppError as exc:
            errors.append({"shot_id": shot.id, "message": exc.message})
            break  # 积分不足 / 并发上限时停止，避免继续失败
    return {"submitted": created, "errors": errors}


def list_shot_versions(db: Session, user: User, project_id: int, shot_id: int) -> list[dict[str, Any]]:
    project = get_project(db, user, project_id)
    shot = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == project.id
        )
    ).scalar_one_or_none()
    if shot is None:
        raise not_found("镜头不存在")
    versions = _versions_for_shots(db, [shot.id]).get(shot.id, [])
    return versions


def select_version(
    db: Session, user: User, project_id: int, shot_id: int, version_id: int
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    shot = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == project.id
        )
    ).scalar_one_or_none()
    if shot is None:
        raise not_found("镜头不存在")
    version = db.execute(
        select(DramaShotVersion).where(
            DramaShotVersion.id == version_id, DramaShotVersion.shot_id == shot.id
        )
    ).scalar_one_or_none()
    if version is None:
        raise not_found("镜头版本不存在")
    db.query(DramaShotVersion).filter(DramaShotVersion.shot_id == shot.id).update(
        {"is_selected": 0}
    )
    version.is_selected = 1
    shot.status = "done"
    shot.updated_at = _now()
    db.commit()
    return {"shot_id": shot.id, "version_id": version.id}


def on_task_succeeded(db: Session, task: Task, assets: list[dict[str, Any]]) -> None:
    """任务成功后写回 drama_shot_versions（由 tasks._succeed_task 调用，不 commit）。"""
    shot_id = (task.params or {}).get("drama_shot_id")
    if not shot_id or not assets:
        return
    shot = db.get(DramaShot, int(shot_id))
    if shot is None:
        return
    video = next((a for a in assets if a.get("asset_type") == "video"), assets[0])
    now = _now()
    db.query(DramaShotVersion).filter(DramaShotVersion.shot_id == shot.id).update(
        {"is_selected": 0}
    )
    db.add(
        DramaShotVersion(
            shot_id=shot.id,
            task_id=task.id,
            video_asset_id=video.get("id"),
            params={
                "prompt": (task.params or {}).get("prompt"),
                "duration": (task.params or {}).get("duration"),
                "resolution": (task.params or {}).get("resolution"),
                "aspect_ratio": (task.params or {}).get("aspect_ratio"),
            },
            tag="usable",
            is_selected=1,
            source="generated",
            created_at=now,
        )
    )
    shot.status = "done"
    shot.updated_at = now


def on_task_failed(db: Session, task: Task) -> None:
    shot_id = (task.params or {}).get("drama_shot_id")
    if not shot_id:
        return
    shot = db.get(DramaShot, int(shot_id))
    if shot is None:
        return
    has_version = db.execute(
        select(func.count()).select_from(DramaShotVersion).where(DramaShotVersion.shot_id == shot.id)
    ).scalar_one()
    shot.status = "done" if has_version else "failed"
    shot.updated_at = _now()


# ---------------------------------------------------------------- 时间线 / 导出


def _selected_version(db: Session, shot_id: int) -> DramaShotVersion | None:
    return db.execute(
        select(DramaShotVersion)
        .where(DramaShotVersion.shot_id == shot_id, DramaShotVersion.is_selected == 1)
        .order_by(DramaShotVersion.id.desc())
        .limit(1)
    ).scalar_one_or_none() or db.execute(
        select(DramaShotVersion)
        .where(DramaShotVersion.shot_id == shot_id)
        .order_by(DramaShotVersion.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def build_timeline(db: Session, user: User, project_id: int, episode_id: int) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    episode = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id, DramaEpisode.project_id == project.id
        )
    ).scalar_one_or_none()
    if episode is None:
        raise not_found("剧集不存在")
    shots = list(
        db.execute(
            select(DramaShot)
            .where(DramaShot.episode_id == episode.id)
            .order_by(DramaShot.sort_order, DramaShot.shot_no)
        ).scalars()
    )
    items = []
    total_ms = 0
    for shot in shots:
        version = _selected_version(db, shot.id)
        if version is None or version.video_asset_id is None:
            continue
        asset = db.get(Asset, version.video_asset_id)
        if asset is None:
            continue
        duration = int(shot.duration_sec or 5) * 1000
        total_ms += duration
        items.append(
            {
                "shot_id": shot.id,
                "shot_no": shot.shot_no,
                "version_id": version.id,
                "video_asset_id": asset.id,
                "url": asset.url,
                "duration_ms": duration,
            }
        )
    if not items:
        raise param_error("本集还没有已选用的镜头成片")
    now = _now()
    timeline = db.execute(
        select(DramaTimeline).where(DramaTimeline.episode_id == episode.id)
    ).scalar_one_or_none()
    if timeline is None:
        timeline = DramaTimeline(
            project_id=project.id,
            episode_id=episode.id,
            items=items,
            status="draft",
            created_at=now,
            updated_at=now,
        )
        db.add(timeline)
    else:
        timeline.items = items
        timeline.updated_at = now
    project.updated_at = now
    db.commit()
    db.refresh(timeline)
    return {
        "id": timeline.id,
        "episode_id": episode.id,
        "items": items,
        "duration_ms": total_ms,
        "status": timeline.status,
    }


def get_timeline(
    db: Session, user: User, project_id: int, episode_id: int
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    timeline = db.execute(
        select(DramaTimeline).where(
            DramaTimeline.project_id == project.id, DramaTimeline.episode_id == episode_id
        )
    ).scalar_one_or_none()
    if timeline is None:
        return {"episode_id": episode_id, "items": [], "duration_ms": 0, "status": "draft"}
    items = timeline.items or []
    return {
        "id": timeline.id,
        "episode_id": episode_id,
        "items": items,
        "duration_ms": sum(int(i.get("duration_ms") or 0) for i in items),
        "status": timeline.status,
    }


def export_episode(
    db: Session, user: User, project_id: int, episode_id: int
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    timeline = get_timeline(db, user, project_id, episode_id)
    items = timeline["items"]
    if not items:
        raise param_error("时间线为空，请先组装时间线")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AppError(50001, "服务器未安装 ffmpeg，暂不能导出", http_status=503)

    paths: list[Path] = []
    for item in items:
        url = str(item.get("url") or "")
        if not url.startswith("/static/"):
            raise param_error("镜头视频不是本地文件，暂不能导出")
        path = (STATIC_DIR / url[len("/static/") :]).resolve()
        if not path.exists():
            raise param_error(f"镜头视频不存在：{url}")
        paths.append(path)
    if not paths:
        raise param_error("没有可导出的镜头视频")

    day = _now().strftime("%Y%m%d")
    folder = DERIVED_ROOT / day
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    out_path = folder / f"{token}.mp4"
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        list_path = Path(fh.name)
        for path in paths:
            fh.write(f"file '{path.as_posix()}'\n")
    try:
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_path),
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
            ],
            capture_output=True,
            timeout=300,
            check=False,
        )
    finally:
        list_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not out_path.exists():
        detail = (proc.stderr or b"").decode("utf-8", "ignore")[-300:]
        raise AppError(50001, "导出失败", http_status=502, data={"detail": detail})

    url = f"/static/uploads/derived/drama/{day}/{out_path.name}"
    duration_ms = timeline["duration_ms"]
    now = _now()
    export = DramaExport(
        project_id=project.id,
        episode_id=episode_id,
        url=url,
        duration_ms=duration_ms,
        size_bytes=out_path.stat().st_size,
        status="succeeded",
        created_at=now,
    )
    db.add(export)
    timeline_row = db.execute(
        select(DramaTimeline).where(
            DramaTimeline.project_id == project.id, DramaTimeline.episode_id == episode_id
        )
    ).scalar_one_or_none()
    if timeline_row:
        timeline_row.status = "exported"
        timeline_row.updated_at = now
    project.status = "done"
    project.updated_at = now
    db.commit()
    db.refresh(export)
    return export_to_dict(export)


def export_to_dict(e: DramaExport) -> dict[str, Any]:
    return {
        "id": e.id,
        "project_id": e.project_id,
        "episode_id": e.episode_id,
        "url": e.url,
        "duration_ms": e.duration_ms,
        "size_bytes": e.size_bytes,
        "status": e.status,
        "created_at": _iso(e.created_at),
    }


def list_exports(db: Session, user: User, project_id: int) -> list[dict[str, Any]]:
    project = get_project(db, user, project_id)
    rows = db.execute(
        select(DramaExport)
        .where(DramaExport.project_id == project.id)
        .order_by(DramaExport.id.desc())
    ).scalars()
    return [export_to_dict(e) for e in rows]


# ---------------------------------------------------------------- 预估 / 总览 / 流水线


def estimate_project(db: Session, user: User, project_id: int) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    shots = list(
        db.execute(
            select(DramaShot)
            .where(DramaShot.project_id == project.id, DramaShot.status != "done")
            .order_by(DramaShot.id)
        ).scalars()
    )
    if not shots:
        shots = list(
            db.execute(select(DramaShot).where(DramaShot.project_id == project.id)).scalars()
        )
    total = 0
    per_shot = 0
    for shot in shots[:1]:
        model = _video_model(db, project, shot)
        params = {
            "prompt": shot.prompt or "镜头",
            "duration": int(shot.duration_sec or 5),
            "resolution": project.default_resolution,
            "aspect_ratio": project.aspect_ratio,
            "has_audio": False,
        }
        try:
            _, _, breakdown = tasks.estimate(db, model.model_key, params)
            per_shot = breakdown.points
        except AppError:
            per_shot = 0
    total = per_shot * max(1, len(shots))
    return {
        "shots": len(shots),
        "per_shot_points": per_shot,
        "min_points": total,
        "max_points": total,
        "balance": _balance(db, user.id),
    }


def _balance(db: Session, user_id: int) -> int:
    from app.modules.credits import service as credits

    return int(credits.summary(db, user_id)["available_points"])


def overview(db: Session, user: User, project_id: int) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    episodes = list(
        db.execute(
            select(DramaEpisode)
            .where(DramaEpisode.project_id == project.id, DramaEpisode.is_deleted == 0)
            .order_by(DramaEpisode.episode_no)
        ).scalars()
    )
    shots = list(
        db.execute(select(DramaShot).where(DramaShot.project_id == project.id)).scalars()
    )
    assets = list(
        db.execute(select(DramaAsset).where(DramaAsset.project_id == project.id)).scalars()
    )
    exports = db.execute(
        select(func.count())
        .select_from(DramaExport)
        .where(DramaExport.project_id == project.id, DramaExport.status == "succeeded")
    ).scalar_one()
    done_shots = sum(1 for s in shots if s.status == "done")
    confirmed_shots = sum(1 for s in shots if s.confirm_status == "confirmed")
    parsed = bool(episodes) and all(e.parse_status == "succeeded" for e in episodes)
    approved = bool(episodes) and all(e.review_status == "approved" for e in episodes)
    storyboard_ready = bool(shots) and all(e.storyboard_status == "confirmed" for e in episodes)

    def step_status(done: bool, started: bool = False) -> str:
        if done:
            return "succeeded"
        return "running" if started else "pending"

    steps = [
        {
            "key": "script",
            "name": "剧本设定",
            "status": step_status(parsed, bool(episodes)),
            "stats": {"episodes": len(episodes), "approved": approved},
            "hint": "解析剧本 → 分集审阅",
        },
        {
            "key": "assets",
            "name": "资产设定",
            "status": step_status(bool(assets), False),
            "stats": {
                "total": len(assets),
                "characters": sum(1 for a in assets if a.asset_type == "character"),
                "props": sum(1 for a in assets if a.asset_type == "prop"),
                "scenes": sum(1 for a in assets if a.asset_type == "scene"),
            },
            "hint": "至少创建 1 个角色 / 道具 / 场景",
        },
        {
            "key": "storyboard",
            "name": "分镜设计",
            "status": step_status(storyboard_ready, bool(shots)),
            "stats": {
                "shots": len(shots),
                "confirmed": confirmed_shots,
                "episodes_confirmed": sum(
                    1 for e in episodes if e.storyboard_status == "confirmed"
                ),
            },
            "hint": "确认分镜后进入制作",
        },
        {
            "key": "production",
            "name": "制作剪辑",
            "status": step_status(bool(shots) and done_shots == len(shots), done_shots > 0),
            "stats": {"done": done_shots, "total": len(shots), "exports": int(exports)},
            "hint": "逐镜生成 → 时间线 → 导出",
        },
    ]
    return {
        "project": project_to_dict(project, counts=_project_counts(db, project.id)),
        "steps": steps,
        "episodes": [episode_to_dict(e) for e in episodes],
    }


def pipeline_state(db: Session, user: User, project_id: int) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    run = db.execute(
        select(DramaPipelineRun)
        .where(DramaPipelineRun.project_id == project.id)
        .order_by(DramaPipelineRun.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    steps = []
    if run:
        rows = db.execute(
            select(DramaPipelineStep)
            .where(DramaPipelineStep.run_id == run.id)
            .order_by(DramaPipelineStep.id)
        ).scalars()
        steps = [
            {
                "step_key": s.step_key,
                "step_name": s.step_name,
                "status": s.status,
                "episode_id": s.episode_id,
                "error_msg": s.error_msg,
                "finished_at": _iso(s.finished_at),
            }
            for s in rows
        ]
    return {
        "run": None
        if run is None
        else {
            "id": run.id,
            "mode": run.mode,
            "status": run.status,
            "current_step": run.current_step,
            "started_at": _iso(run.started_at),
            "finished_at": _iso(run.finished_at),
        },
        "steps": steps,
        "overview": overview(db, user, project_id),
    }


def start_pipeline(db: Session, user: User, project_id: int, mode: str = "auto_gate") -> dict[str, Any]:
    project = get_project(db, user, project_id)
    episodes = list(
        db.execute(
            select(DramaEpisode).where(
                DramaEpisode.project_id == project.id, DramaEpisode.is_deleted == 0
            )
        ).scalars()
    )
    if not episodes:
        raise param_error("请先导入剧本再启动解析")
    # 取消旧的运行实例
    db.query(DramaPipelineRun).filter(
        DramaPipelineRun.project_id == project.id,
        DramaPipelineRun.status.in_(["running", "awaiting_review", "paused"]),
    ).update({"status": "canceled", "updated_at": _now()})
    now = _now()
    run = DramaPipelineRun(
        project_id=project.id,
        space_id=0,
        user_id=user.id,
        mode=mode if mode in ("auto", "auto_gate") else "auto_gate",
        status="running",
        current_step="script_parse",
        started_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(run)
    db.flush()
    parse_step = DramaPipelineStep(
        run_id=run.id,
        project_id=project.id,
        step_key="script_parse",
        step_name="剧本解析",
        status="running",
        attempt=1,
        started_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(parse_step)
    db.flush()
    result = parse_project(db, user, project.id)
    parse_step.status = "succeeded"
    parse_step.finished_at = _now()
    parse_step.updated_at = parse_step.finished_at
    story_step = DramaPipelineStep(
        run_id=run.id,
        project_id=project.id,
        step_key="storyboard",
        step_name="分镜设计",
        status="awaiting_review",
        depends_on=[parse_step.id],
        attempt=1,
        started_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(story_step)
    run.status = "awaiting_review" if run.mode == "auto_gate" else "running"
    run.current_step = "storyboard"
    run.updated_at = _now()
    db.commit()
    state = pipeline_state(db, user, project.id)
    state["parse"] = result
    return state


def approve_pipeline_step(
    db: Session, user: User, project_id: int, step_key: str
) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    run = db.execute(
        select(DramaPipelineRun)
        .where(DramaPipelineRun.project_id == project.id)
        .order_by(DramaPipelineRun.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is None:
        raise not_found("没有运行实例")
    step = db.execute(
        select(DramaPipelineStep).where(
            DramaPipelineStep.run_id == run.id, DramaPipelineStep.step_key == step_key
        )
    ).scalar_one_or_none()
    if step is None:
        raise not_found("步骤不存在")
    step.status = "succeeded"
    step.finished_at = _now()
    step.updated_at = step.finished_at
    if step_key == "storyboard":
        next_step = DramaPipelineStep(
            run_id=run.id,
            project_id=project.id,
            step_key="shot_video",
            step_name="逐镜视频生成",
            status="pending",
            depends_on=[step.id],
            created_at=_now(),
            updated_at=_now(),
        )
        db.add(next_step)
        run.current_step = "shot_video"
        run.status = "running"
    run.updated_at = _now()
    db.commit()
    return pipeline_state(db, user, project.id)


def cancel_pipeline(db: Session, user: User, project_id: int) -> dict[str, Any]:
    project = get_project(db, user, project_id)
    run = db.execute(
        select(DramaPipelineRun)
        .where(
            DramaPipelineRun.project_id == project.id,
            DramaPipelineRun.status.in_(["running", "awaiting_review", "paused"]),
        )
        .order_by(DramaPipelineRun.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is not None:
        run.status = "canceled"
        run.finished_at = _now()
        run.updated_at = run.finished_at
        db.query(DramaPipelineStep).filter(
            DramaPipelineStep.run_id == run.id,
            DramaPipelineStep.status.in_(["pending", "queued", "running", "awaiting_review"]),
        ).update({"status": "canceled", "updated_at": _now()})
        db.commit()
    return pipeline_state(db, user, project.id)
