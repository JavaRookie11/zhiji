"""一键成片：从剧本站到分镜、镜头视频、时间线和最终导出。

这条线把“剧本”拆成可执行镜头：先按“第 N 集”分集，再把每集文本切成句子/场景/镜头；
每个镜头可以单独生成视频，最后按镜头顺序拼成时间线，导出用 ffmpeg concat。
当前解析是确定性切分、模型走 mock，是为了先把项目/剧集/镜头/版本/时间线的数据关系跑通；
真实 LLM 和视频模型接进来时，只换解析与生成实现，表结构不用动。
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
    ZhuanJuXiangMu = db.execute(
        select(DramaProject).where(
            DramaProject.id == project_id,
            DramaProject.user_id == user.id,
            DramaProject.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if ZhuanJuXiangMu is None:
        raise not_found("项目不存在")
    return ZhuanJuXiangMu


def _project_counts(db: Session, project_id: int) -> dict[str, int]:
    JuJiLieBiao = db.execute(
        select(func.count()).select_from(DramaEpisode).where(
            DramaEpisode.project_id == project_id, DramaEpisode.is_deleted == 0
        )
    ).scalar_one()
    JingTouLieBiao = db.execute(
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
        "episode_count": int(JuJiLieBiao),
        "shot_count": int(JingTouLieBiao),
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


def create_project(db: Session, user: User, QingQiuTi: dict[str, Any]) -> DramaProject:
    name = str(QingQiuTi.get("name") or "").strip()
    if not (1 <= len(name) <= 40):
        raise param_error("项目名称需为 1–40 字")
    style = str(QingQiuTi.get("style") or "realistic")
    if style not in STYLES:
        raise param_error("项目风格不合法")
    HuaMianBiLi = str(QingQiuTi.get("aspect_ratio") or "9:16")
    if HuaMianBiLi not in ASPECTS:
        raise param_error("画面比例只能是 9:16 或 16:9")
    duration_mode = str(QingQiuTi.get("duration_mode") or "auto")
    if duration_mode not in DURATION_MODES:
        raise param_error("时长控制方式不合法")
    DangQianShiJian = _now()
    ZhuanJuXiangMu = DramaProject(
        space_id=0,
        user_id=user.id,
        name=name,
        style=style,
        aspect_ratio=HuaMianBiLi,
        duration_mode=duration_mode,
        duration_value=int(QingQiuTi["duration_value"]) if QingQiuTi.get("duration_value") else None,
        max_shot_seconds=max(1, min(30, int(QingQiuTi.get("max_shot_seconds") or 30))),
        default_video_model_id=QingQiuTi.get("default_video_model_id"),
        default_resolution=str(QingQiuTi.get("default_resolution") or "720P"),
        script_source=str(QingQiuTi.get("script_source") or "upload"),
        episode_range=QingQiuTi.get("episode_range"),
        world_name=QingQiuTi.get("world_name"),
        world_desc=QingQiuTi.get("world_desc"),
        style_ref=QingQiuTi.get("style_ref"),
        status="draft",
        is_deleted=0,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(ZhuanJuXiangMu)
    db.commit()
    db.refresh(ZhuanJuXiangMu)
    return ZhuanJuXiangMu


def patch_project(db: Session, user: User, project_id: int, QingQiuTi: dict[str, Any]) -> DramaProject:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    for key in ("name", "world_name", "world_desc", "style_ref", "cover_url", "episode_range"):
        if key in QingQiuTi:
            value = QingQiuTi[key]
            if key == "name":
                value = str(value or "").strip()
                if not (1 <= len(value) <= 40):
                    raise param_error("项目名称需为 1–40 字")
            setattr(ZhuanJuXiangMu, key, value)
    if "style" in QingQiuTi and QingQiuTi["style"] in STYLES:
        ZhuanJuXiangMu.style = QingQiuTi["style"]
    if "aspect_ratio" in QingQiuTi and QingQiuTi["aspect_ratio"] in ASPECTS:
        ZhuanJuXiangMu.aspect_ratio = QingQiuTi["aspect_ratio"]
    if "default_video_model_id" in QingQiuTi:
        ZhuanJuXiangMu.default_video_model_id = QingQiuTi["default_video_model_id"]
    if "default_resolution" in QingQiuTi:
        ZhuanJuXiangMu.default_resolution = str(QingQiuTi["default_resolution"])
    if "max_shot_seconds" in QingQiuTi:
        ZhuanJuXiangMu.max_shot_seconds = max(1, min(30, int(QingQiuTi["max_shot_seconds"])))
    ZhuanJuXiangMu.updated_at = _now()
    db.commit()
    db.refresh(ZhuanJuXiangMu)
    return ZhuanJuXiangMu


def delete_project(db: Session, user: User, project_id: int) -> None:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    ZhuanJuXiangMu.is_deleted = 1
    ZhuanJuXiangMu.updated_at = _now()
    DangQianShiJian = ZhuanJuXiangMu.updated_at
    db.query(DramaEpisode).filter(DramaEpisode.project_id == ZhuanJuXiangMu.id).update(
        {"is_deleted": 1, "updated_at": DangQianShiJian}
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
    ZhuanJuXiangMu = get_project(db, user, project_id)
    rows = db.execute(
        select(DramaEpisode)
        .where(DramaEpisode.project_id == ZhuanJuXiangMu.id, DramaEpisode.is_deleted == 0)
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
            QingQiuTi = text[start:end].strip()
            if QingQiuTi:
                out.append((title or f"第 {idx + 1} 集", QingQiuTi))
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
    ZhuanJuXiangMu = get_project(db, user, project_id)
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
    DangQianShiJian = _now()
    rows: list[DramaEpisode] = []
    for idx, (title, QingQiuTi) in enumerate(_split_episodes(text), start=1):
        JuJi = DramaEpisode(
            project_id=ZhuanJuXiangMu.id,
            episode_no=idx,
            title=title,
            script_text=QingQiuTi,
            word_count=len(TAG_RE.sub("", QingQiuTi)),
            review_status="pending",
            parse_status="pending",
            storyboard_status="pending",
            is_deleted=0,
            created_at=DangQianShiJian,
            updated_at=DangQianShiJian,
        )
        db.add(JuJi)
        rows.append(JuJi)
    ZhuanJuXiangMu.status = "draft"
    ZhuanJuXiangMu.updated_at = DangQianShiJian
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


def patch_episode(
    db: Session, user: User, project_id: int, episode_id: int, QingQiuTi: dict[str, Any]
) -> DramaEpisode:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JuJi = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id,
            DramaEpisode.project_id == ZhuanJuXiangMu.id,
            DramaEpisode.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if JuJi is None:
        raise not_found("剧集不存在")
    if JuJi.review_status == "approved":
        raise param_error("剧集已审阅通过，请先撤销审阅")
    if "title" in QingQiuTi:
        JuJi.title = str(QingQiuTi["title"] or "").strip()[:64]
    if "script_text" in QingQiuTi:
        JuJi.script_text = str(QingQiuTi["script_text"] or "")
        JuJi.word_count = len(TAG_RE.sub("", JuJi.script_text))
        JuJi.parse_status = "pending"
        JuJi.storyboard_status = "pending"
    JuJi.updated_at = _now()
    ZhuanJuXiangMu.updated_at = JuJi.updated_at
    db.commit()
    db.refresh(JuJi)
    return JuJi


def approve_episode(db: Session, user: User, project_id: int, episode_id: int, approved: bool) -> DramaEpisode:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JuJi = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id, DramaEpisode.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JuJi is None:
        raise not_found("剧集不存在")
    JuJi.review_status = "approved" if approved else "pending"
    JuJi.updated_at = _now()
    ZhuanJuXiangMu.status = "review" if approved else "draft"
    ZhuanJuXiangMu.updated_at = JuJi.updated_at
    db.commit()
    db.refresh(JuJi)
    return JuJi


# ---------------------------------------------------------------- 剧本解析 → 分场 / 分镜


def _style_prompt(ZhuanJuXiangMu: DramaProject) -> str:
    FengGeMiaoShuLieBiao = [f"{STYLES.get(ZhuanJuXiangMu.style, ZhuanJuXiangMu.style)}风格", f"{ZhuanJuXiangMu.aspect_ratio} 画幅"]
    if ZhuanJuXiangMu.world_name:
        FengGeMiaoShuLieBiao.append(f"世界：{ZhuanJuXiangMu.world_name}")
    if ZhuanJuXiangMu.world_desc:
        FengGeMiaoShuLieBiao.append(ZhuanJuXiangMu.world_desc[:120])
    if ZhuanJuXiangMu.style_ref:
        FengGeMiaoShuLieBiao.append(f"画风：{ZhuanJuXiangMu.style_ref[:120]}")
    return "，".join(FengGeMiaoShuLieBiao)


def parse_episode(db: Session, ZhuanJuXiangMu: DramaProject, JuJi: DramaEpisode) -> dict[str, int]:
    text = (JuJi.script_text or "").strip()
    if not text:
        raise param_error(f"第 {JuJi.episode_no} 集剧本为空")
    # 先按句号/问号/换行切成句子；中文剧本没有分场标记时，这是最稳的切镜方式。
    WenBenDuanLieBiao = [s.strip() for s in SENTENCE_RE.findall(text) if len(s.strip()) >= 4]
    if not WenBenDuanLieBiao:
        WenBenDuanLieBiao = [text[:200]]
    WenBenDuanLieBiao = WenBenDuanLieBiao[:MAX_SHOTS_PER_EPISODE]
    DangQianShiJian = _now()
    # 重新解析先清掉本集旧分场/分镜，避免新旧镜头混在一起；已生成版本随镜头一起清。
    db.query(DramaShot).filter(DramaShot.episode_id == JuJi.id).delete(synchronize_session=False)
    db.query(DramaScene).filter(DramaScene.episode_id == JuJi.id).delete(synchronize_session=False)
    db.flush()

    FengGeJiChu = _style_prompt(ZhuanJuXiangMu)
    ChangJingShu = 0
    JingTouLieBiao = 0
    MeiChangJingJingTouShu = 4
    # 每 4 镜归一场是当前约定；等真实 LLM 分场后，这个常量会被模型结果替换。
    for ChangJingSuoYin in range(0, len(WenBenDuanLieBiao), MeiChangJingJingTouShu):
        WenBenKuai = WenBenDuanLieBiao[ChangJingSuoYin : ChangJingSuoYin + MeiChangJingJingTouShu]
        ChangJing = DramaScene(
            project_id=ZhuanJuXiangMu.id,
            episode_id=JuJi.id,
            scene_no=ChangJingShu + 1,
            name=f"第 {ChangJingShu + 1} 场 · {_scene_name(WenBenKuai[0])}",
            script_text="".join(WenBenKuai)[:2000],
            confirm_status="pending",
            sort_order=ChangJingShu,
            created_at=DangQianShiJian,
            updated_at=DangQianShiJian,
        )
        db.add(ChangJing)
        db.flush()
        ChangJingShu += 1
        for WenBenDuan in WenBenKuai:
            JingTouLieBiao += 1
            db.add(
                DramaShot(
                    project_id=ZhuanJuXiangMu.id,
                    episode_id=JuJi.id,
                    scene_id=ChangJing.id,
                    sort_order=JingTouLieBiao - 1,
                    shot_no=JingTouLieBiao,
                    script_text=WenBenDuan,
                    prompt=f"{FengGeJiChu}。镜头：{WenBenDuan}",
                    video_model_id=ZhuanJuXiangMu.default_video_model_id,
                    resolution=ZhuanJuXiangMu.default_resolution,
                    duration_sec=min(ZhuanJuXiangMu.max_shot_seconds, 5),
                    mode="text",
                    refs=[],
                    extra_refs=[],
                    confirm_status="pending",
                    status="pending",
                    created_at=DangQianShiJian,
                    updated_at=DangQianShiJian,
                )
            )
    JuJi.parse_status = "succeeded"
    JuJi.storyboard_status = "pending"
    JuJi.updated_at = DangQianShiJian
    ZhuanJuXiangMu.status = "review"
    ZhuanJuXiangMu.updated_at = DangQianShiJian
    db.commit()
    return {"scenes": ChangJingShu, "shots": JingTouLieBiao}


def _scene_name(segment: str) -> str:
    GanJingWenBen = re.sub(r"[^\w\u4e00-\u9fff]", "", segment)
    return GanJingWenBen[:12] or "场景"


def parse_project(db: Session, user: User, project_id: int, episode_id: int | None = None) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    stmt = select(DramaEpisode).where(
        DramaEpisode.project_id == ZhuanJuXiangMu.id, DramaEpisode.is_deleted == 0
    )
    if episode_id is not None:
        stmt = stmt.where(DramaEpisode.id == episode_id)
    JuJiLieBiao = list(db.execute(stmt.order_by(DramaEpisode.episode_no)).scalars())
    if not JuJiLieBiao:
        raise param_error("请先导入剧本")
    ZongChangJingShu = 0
    ZongJingTouShu = 0
    for JuJi in JuJiLieBiao:
        JieGuo = parse_episode(db, ZhuanJuXiangMu, JuJi)
        ZongChangJingShu += JieGuo["scenes"]
        ZongJingTouShu += JieGuo["shots"]
    return {"episodes": len(JuJiLieBiao), "scenes": ZongChangJingShu, "shots": ZongJingTouShu}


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
    ZhuanJuXiangMu = get_project(db, user, project_id)
    rows = list(
        db.execute(
            select(DramaAsset)
            .where(DramaAsset.project_id == ZhuanJuXiangMu.id)
            .order_by(DramaAsset.asset_type, DramaAsset.id)
        ).scalars()
    )
    image_ids = [a.main_image_asset_id for a in rows if a.main_image_asset_id]
    urls: dict[int, str] = {}
    if image_ids:
        for ZiChan in db.execute(select(Asset).where(Asset.id.in_(image_ids))).scalars():
            urls[ZiChan.id] = ZiChan.url
    return [asset_to_dict(a, urls.get(a.main_image_asset_id or 0)) for a in rows]


def asset_detail(db: Session, ZiChan: DramaAsset) -> dict[str, Any]:
    url = None
    if ZiChan.main_image_asset_id:
        row = db.get(Asset, ZiChan.main_image_asset_id)
        url = row.url if row else None
    return asset_to_dict(ZiChan, url)


def create_asset(db: Session, user: User, project_id: int, QingQiuTi: dict[str, Any]) -> DramaAsset:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    asset_type = str(QingQiuTi.get("asset_type") or "character")
    if asset_type not in ASSET_TYPES:
        raise param_error("资产类型只能是 character / prop / scene")
    name = str(QingQiuTi.get("name") or "").strip()
    if not (1 <= len(name) <= 64):
        raise param_error("资产名称需为 1–64 字")
    image_id = QingQiuTi.get("main_image_asset_id")
    if image_id is not None:
        owned = db.execute(
            select(Asset).where(Asset.id == image_id, Asset.user_id == user.id)
        ).scalar_one_or_none()
        if owned is None:
            raise not_found("形象图素材不存在")
    DangQianShiJian = _now()
    ZiChan = DramaAsset(
        project_id=ZhuanJuXiangMu.id,
        asset_type=asset_type,
        name=name,
        description=QingQiuTi.get("description"),
        prompt=QingQiuTi.get("prompt"),
        background=QingQiuTi.get("background"),
        main_image_asset_id=image_id,
        episode_ids=QingQiuTi.get("episode_ids") or [],
        review_status="confirmed",
        status="ready" if image_id else "pending",
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(ZiChan)
    ZhuanJuXiangMu.updated_at = DangQianShiJian
    db.commit()
    db.refresh(ZiChan)
    return ZiChan


def patch_asset(
    db: Session, user: User, project_id: int, asset_id: int, QingQiuTi: dict[str, Any]
) -> DramaAsset:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    ZiChan = db.execute(
        select(DramaAsset).where(
            DramaAsset.id == asset_id, DramaAsset.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if ZiChan is None:
        raise not_found("资产不存在")
    for key in ("description", "prompt", "background"):
        if key in QingQiuTi:
            setattr(ZiChan, key, QingQiuTi[key])
    if "name" in QingQiuTi:
        name = str(QingQiuTi["name"] or "").strip()
        if not (1 <= len(name) <= 64):
            raise param_error("资产名称需为 1–64 字")
        ZiChan.name = name
    if "episode_ids" in QingQiuTi:
        ZiChan.episode_ids = QingQiuTi["episode_ids"] or []
    if "main_image_asset_id" in QingQiuTi:
        image_id = QingQiuTi["main_image_asset_id"]
        if image_id is not None:
            owned = db.execute(
                select(Asset).where(Asset.id == image_id, Asset.user_id == user.id)
            ).scalar_one_or_none()
            if owned is None:
                raise not_found("形象图素材不存在")
        ZiChan.main_image_asset_id = image_id
        ZiChan.status = "ready" if image_id else "pending"
    ZiChan.updated_at = _now()
    ZhuanJuXiangMu.updated_at = ZiChan.updated_at
    db.commit()
    db.refresh(ZiChan)
    return ZiChan


def delete_asset(db: Session, user: User, project_id: int, asset_id: int) -> None:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    ZiChan = db.execute(
        select(DramaAsset).where(
            DramaAsset.id == asset_id, DramaAsset.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if ZiChan is None:
        raise not_found("资产不存在")
    db.delete(ZiChan)
    db.commit()


# ---------------------------------------------------------------- 分镜


def _shot_to_dict(JingTou: DramaShot, versions: list[DramaShotVersion] | None = None) -> dict[str, Any]:
    data = {
        "id": JingTou.id,
        "scene_id": JingTou.scene_id,
        "shot_no": JingTou.shot_no,
        "sort_order": JingTou.sort_order,
        "script_text": JingTou.script_text,
        "prompt": JingTou.prompt,
        "video_model_id": JingTou.video_model_id,
        "resolution": JingTou.resolution,
        "duration_sec": JingTou.duration_sec,
        "mode": JingTou.mode,
        "refs": JingTou.refs or [],
        "confirm_status": JingTou.confirm_status,
        "status": JingTou.status,
        "updated_at": _iso(JingTou.updated_at),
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
    ZiChanIdLieBiao = [v.video_asset_id for v in rows if v.video_asset_id]
    urls: dict[int, str] = {}
    if ZiChanIdLieBiao:
        for ZiChan in db.execute(select(Asset).where(Asset.id.in_(ZiChanIdLieBiao))).scalars():
            urls[ZiChan.id] = ZiChan.url
    out: dict[int, list[dict[str, Any]]] = {}
    for v in rows:
        out.setdefault(v.shot_id, []).append(version_to_dict(v, urls.get(v.video_asset_id or 0)))
    return out


def get_storyboard(
    db: Session, user: User, project_id: int, episode_id: int | None = None
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    ep_stmt = select(DramaEpisode).where(
        DramaEpisode.project_id == ZhuanJuXiangMu.id, DramaEpisode.is_deleted == 0
    )
    if episode_id is not None:
        ep_stmt = ep_stmt.where(DramaEpisode.id == episode_id)
    JuJiLieBiao = list(db.execute(ep_stmt.order_by(DramaEpisode.episode_no)).scalars())
    episode_ids = [e.id for e in JuJiLieBiao]
    ChangJingShu = (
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
    JingTouLieBiao = (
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
    versions = _versions_for_shots(db, [s.id for s in JingTouLieBiao])
    shots_by_scene: dict[int, list[dict[str, Any]]] = {}
    for s in JingTouLieBiao:
        shots_by_scene.setdefault(s.scene_id or 0, []).append(
            _shot_to_dict(s, versions.get(s.id, []))
        )
    scenes_by_episode: dict[int, list[dict[str, Any]]] = {}
    for sc in ChangJingShu:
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
            for e in JuJiLieBiao
        ]
    }


def patch_shot(
    db: Session, user: User, project_id: int, shot_id: int, QingQiuTi: dict[str, Any]
) -> DramaShot:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JingTou = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JingTou is None:
        raise not_found("镜头不存在")
    for key in ("script_text", "prompt"):
        if key in QingQiuTi:
            setattr(JingTou, key, QingQiuTi[key])
    if "duration_sec" in QingQiuTi and QingQiuTi["duration_sec"] is not None:
        JingTou.duration_sec = max(1, min(ZhuanJuXiangMu.max_shot_seconds, int(QingQiuTi["duration_sec"])))
    if "resolution" in QingQiuTi:
        JingTou.resolution = QingQiuTi["resolution"]
    if "video_model_id" in QingQiuTi:
        JingTou.video_model_id = QingQiuTi["video_model_id"]
    if "confirm_status" in QingQiuTi and QingQiuTi["confirm_status"] in ("pending", "confirmed"):
        JingTou.confirm_status = QingQiuTi["confirm_status"]
    if "status" in QingQiuTi and QingQiuTi["status"] in ("pending", "generating", "done", "failed"):
        JingTou.status = QingQiuTi["status"]
    if "refs" in QingQiuTi and isinstance(QingQiuTi["refs"], list):
        JingTou.refs = QingQiuTi["refs"]
    JingTou.updated_at = _now()
    ZhuanJuXiangMu.updated_at = JingTou.updated_at
    db.commit()
    db.refresh(JingTou)
    return JingTou


def add_shot(db: Session, user: User, project_id: int, QingQiuTi: dict[str, Any]) -> DramaShot:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    scene_id = QingQiuTi.get("scene_id")
    if not scene_id:
        raise param_error("请指定场景")
    ChangJing = db.execute(
        select(DramaScene).where(
            DramaScene.id == scene_id, DramaScene.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if ChangJing is None:
        raise not_found("场景不存在")
    max_no = db.execute(
        select(func.max(DramaShot.shot_no)).where(DramaShot.episode_id == ChangJing.episode_id)
    ).scalar_one() or 0
    DangQianShiJian = _now()
    JingTou = DramaShot(
        project_id=ZhuanJuXiangMu.id,
        episode_id=ChangJing.episode_id,
        scene_id=ChangJing.id,
        sort_order=int(max_no),
        shot_no=int(max_no) + 1,
        script_text=QingQiuTi.get("script_text") or "空白镜头",
        prompt=QingQiuTi.get("prompt") or f"{_style_prompt(project)}。空白镜头",
        video_model_id=ZhuanJuXiangMu.default_video_model_id,
        resolution=ZhuanJuXiangMu.default_resolution,
        duration_sec=min(ZhuanJuXiangMu.max_shot_seconds, 5),
        mode="text",
        refs=[],
        extra_refs=[],
        confirm_status="pending",
        status="pending",
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(JingTou)
    ZhuanJuXiangMu.updated_at = DangQianShiJian
    db.commit()
    db.refresh(JingTou)
    return JingTou


def delete_shot(db: Session, user: User, project_id: int, shot_id: int) -> None:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JingTou = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JingTou is None:
        raise not_found("镜头不存在")
    db.query(DramaShotVersion).filter(DramaShotVersion.shot_id == JingTou.id).delete(
        synchronize_session=False
    )
    db.delete(JingTou)
    db.commit()


def approve_storyboard(db: Session, user: User, project_id: int, episode_id: int) -> dict[str, int]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JuJi = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id, DramaEpisode.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JuJi is None:
        raise not_found("剧集不存在")
    DangQianShiJian = _now()
    db.query(DramaScene).filter(DramaScene.episode_id == JuJi.id).update(
        {"confirm_status": "confirmed", "updated_at": DangQianShiJian}
    )
    JingTouLieBiao = db.execute(select(DramaShot).where(DramaShot.episode_id == JuJi.id)).scalars()
    count = 0
    for JingTou in JingTouLieBiao:
        JingTou.confirm_status = "confirmed"
        JingTou.updated_at = DangQianShiJian
        count += 1
    JuJi.storyboard_status = "confirmed"
    JuJi.updated_at = DangQianShiJian
    ZhuanJuXiangMu.status = "producing"
    ZhuanJuXiangMu.updated_at = DangQianShiJian
    db.commit()
    return {"shots": count}


# ---------------------------------------------------------------- 镜头生成


def _video_model(db: Session, ZhuanJuXiangMu: DramaProject, JingTou: DramaShot) -> ModelRegistry:
    if JingTou.video_model_id:
        return registry.get_model(db, JingTou.video_model_id)
    if ZhuanJuXiangMu.default_video_model_id:
        return registry.get_model(db, ZhuanJuXiangMu.default_video_model_id)
    models = registry.list_models(db, capability="text_to_video")
    if not models:
        raise param_error("没有可用的视频模型，请先在后台配置")
    return models[0]


def generate_shot(db: Session, user: User, JingTou: DramaShot, ZhuanJuXiangMu: DramaProject) -> dict[str, Any]:
    MoXing = _video_model(db, ZhuanJuXiangMu, JingTou)
    NengLi = MoXing.capabilities or {}
    FenBianLvLieBiao = [str(x) for x in (NengLi.get("resolution_options") or [])]
    # 项目默认分辨率不在模型能力里时，退到模型支持的第一个档位，别把渠道不认识的值发过去。
    FenBianLv = ZhuanJuXiangMu.default_resolution if ZhuanJuXiangMu.default_resolution in FenBianLvLieBiao else (
        FenBianLvLieBiao[0] if FenBianLvLieBiao else ZhuanJuXiangMu.default_resolution
    )
    BiLiLieBiao = [str(x) for x in (NengLi.get("aspect_ratios") or [])]
    HuaMianBiLi = ZhuanJuXiangMu.aspect_ratio if ZhuanJuXiangMu.aspect_ratio in BiLiLieBiao else (
        BiLiLieBiao[0] if BiLiLieBiao else ZhuanJuXiangMu.aspect_ratio
    )
    ShiChangLieBiao = [int(x) for x in (NengLi.get("durations") or []) if str(x).isdigit()]
    QiWangShiChang = int(JingTou.duration_sec or 5)
    ShiChang = QiWangShiChang if not ShiChangLieBiao or QiWangShiChang in ShiChangLieBiao else min(ShiChangLieBiao, key=lambda x: abs(x - QiWangShiChang))

    # 镜头 refs 里存的是剧集资产 id；提交前换成真实可用的图片地址，最多 4 张，多了渠道会拒。
    CanKaoTuIdLieBiao: list[int] = []
    refs = JingTou.refs or []
    ZiChanIdLieBiao = [int(r.get("asset_id")) for r in refs if isinstance(r, dict) and r.get("asset_id")]
    if ZiChanIdLieBiao:
        for a in db.execute(
            select(DramaAsset).where(
                DramaAsset.id.in_(ZiChanIdLieBiao), DramaAsset.project_id == ZhuanJuXiangMu.id
            )
        ).scalars():
            if a.main_image_asset_id:
                CanKaoTuIdLieBiao.append(a.main_image_asset_id)
    if JingTou.station_image_asset_id:
        CanKaoTuIdLieBiao.append(JingTou.station_image_asset_id)
    JieXiCanKaoTuLieBiao = (
        studio.resolve_reference_assets(db, user, CanKaoTuIdLieBiao[:4], expected_type="image")
        if CanKaoTuIdLieBiao
        else []
    )
    params: dict[str, Any] = {
        "prompt": JingTou.prompt or JingTou.script_text or "镜头",
        "duration": ShiChang,
        "resolution": FenBianLv,
        "aspect_ratio": HuaMianBiLi,
        "has_audio": False,
        "reference_image_count": len(JieXiCanKaoTuLieBiao),
        "drama_shot_id": JingTou.id,
        "episode_id": JingTou.episode_id,
    }
    if JieXiCanKaoTuLieBiao:
        params["reference_assets"] = JieXiCanKaoTuLieBiao
    # 生成不是同步返回：先落任务、冻结积分，成功后由统一轮询写回镜头版本。
    RenWu, ShiFouXinJian = tasks.create_task(
        db,
        user=user,
        biz_type="video",
        model_key=MoXing.model_key,
        params=params,
        project_type="drama",
        project_id=ZhuanJuXiangMu.id,
    )
    JingTou.status = "generating"
    JingTou.updated_at = _now()
    ZhuanJuXiangMu.updated_at = JingTou.updated_at
    db.commit()
    return {
        "task_no": RenWu.task_no,
        "status": RenWu.status,
        "estimated_points": RenWu.estimated_points,
        "created": ShiFouXinJian,
        "shot_id": JingTou.id,
    }


def generate_shot_by_id(
    db: Session, user: User, project_id: int, shot_id: int
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JingTou = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JingTou is None:
        raise not_found("镜头不存在")
    return generate_shot(db, user, JingTou, ZhuanJuXiangMu)


def generate_pending_shots(
    db: Session, user: User, project_id: int, *, limit: int = 5, episode_id: int | None = None
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    stmt = select(DramaShot).where(
        DramaShot.project_id == ZhuanJuXiangMu.id, DramaShot.status.in_(["pending", "failed"])
    )
    if episode_id is not None:
        stmt = stmt.where(DramaShot.episode_id == episode_id)
    JingTouLieBiao = list(db.execute(stmt.order_by(DramaShot.sort_order).limit(limit)).scalars())
    created = []
    errors = []
    for JingTou in JingTouLieBiao:
        try:
            JieGuo = generate_shot(db, user, JingTou, ZhuanJuXiangMu)
            created.append(JieGuo)
        except AppError as exc:
            errors.append({"shot_id": JingTou.id, "message": exc.message})
            break  # 积分不足 / 并发上限时停止，避免继续失败
    return {"submitted": created, "errors": errors}


def list_shot_versions(db: Session, user: User, project_id: int, shot_id: int) -> list[dict[str, Any]]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JingTou = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JingTou is None:
        raise not_found("镜头不存在")
    versions = _versions_for_shots(db, [JingTou.id]).get(JingTou.id, [])
    return versions


def select_version(
    db: Session, user: User, project_id: int, shot_id: int, version_id: int
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JingTou = db.execute(
        select(DramaShot).where(
            DramaShot.id == shot_id, DramaShot.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JingTou is None:
        raise not_found("镜头不存在")
    BanBen = db.execute(
        select(DramaShotVersion).where(
            DramaShotVersion.id == version_id, DramaShotVersion.shot_id == JingTou.id
        )
    ).scalar_one_or_none()
    if BanBen is None:
        raise not_found("镜头版本不存在")
    db.query(DramaShotVersion).filter(DramaShotVersion.shot_id == JingTou.id).update(
        {"is_selected": 0}
    )
    BanBen.is_selected = 1
    JingTou.status = "done"
    JingTou.updated_at = _now()
    db.commit()
    return {"shot_id": JingTou.id, "version_id": BanBen.id}


def on_task_succeeded(db: Session, RenWu: Task, ZiChanLieBiao: list[dict[str, Any]]) -> None:
    """任务成功后写回 drama_shot_versions（由 tasks._succeed_task 调用，不 commit）。"""
    shot_id = (RenWu.params or {}).get("drama_shot_id")
    if not shot_id or not ZiChanLieBiao:
        return
    JingTou = db.get(DramaShot, int(shot_id))
    if JingTou is None:
        return
    video = next((a for a in ZiChanLieBiao if a.get("asset_type") == "video"), ZiChanLieBiao[0])
    DangQianShiJian = _now()
    db.query(DramaShotVersion).filter(DramaShotVersion.shot_id == JingTou.id).update(
        {"is_selected": 0}
    )
    db.add(
        DramaShotVersion(
            shot_id=JingTou.id,
            task_id=RenWu.id,
            video_asset_id=video.get("id"),
            params={
                "prompt": (RenWu.params or {}).get("prompt"),
                "duration": (RenWu.params or {}).get("duration"),
                "resolution": (RenWu.params or {}).get("resolution"),
                "aspect_ratio": (RenWu.params or {}).get("aspect_ratio"),
            },
            tag="usable",
            is_selected=1,
            source="generated",
            created_at=DangQianShiJian,
        )
    )
    JingTou.status = "done"
    JingTou.updated_at = DangQianShiJian


def on_task_failed(db: Session, RenWu: Task) -> None:
    shot_id = (RenWu.params or {}).get("drama_shot_id")
    if not shot_id:
        return
    JingTou = db.get(DramaShot, int(shot_id))
    if JingTou is None:
        return
    has_version = db.execute(
        select(func.count()).select_from(DramaShotVersion).where(DramaShotVersion.shot_id == JingTou.id)
    ).scalar_one()
    JingTou.status = "done" if has_version else "failed"
    JingTou.updated_at = _now()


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
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JuJi = db.execute(
        select(DramaEpisode).where(
            DramaEpisode.id == episode_id, DramaEpisode.project_id == ZhuanJuXiangMu.id
        )
    ).scalar_one_or_none()
    if JuJi is None:
        raise not_found("剧集不存在")
    JingTouLieBiao = list(
        db.execute(
            select(DramaShot)
            .where(DramaShot.episode_id == JuJi.id)
            .order_by(DramaShot.sort_order, DramaShot.shot_no)
        ).scalars()
    )
    items = []
    ZongShiChangHaoMiao = 0
    # 时间线只收“已选用版本”的镜头；没生成视频或资产已经被删的镜头直接跳过，不占时间线。
    for JingTou in JingTouLieBiao:
        BanBen = _selected_version(db, JingTou.id)
        if BanBen is None or BanBen.video_asset_id is None:
            continue
        ZiChan = db.get(Asset, BanBen.video_asset_id)
        if ZiChan is None:
            continue
        ShiChang = int(JingTou.duration_sec or 5) * 1000
        ZongShiChangHaoMiao += ShiChang
        items.append(
            {
                "shot_id": JingTou.id,
                "shot_no": JingTou.shot_no,
                "version_id": BanBen.id,
                "video_asset_id": ZiChan.id,
                "url": ZiChan.url,
                "duration_ms": ShiChang,
            }
        )
    if not items:
        raise param_error("本集还没有已选用的镜头成片")
    DangQianShiJian = _now()
    ShiJianXian = db.execute(
        select(DramaTimeline).where(DramaTimeline.episode_id == JuJi.id)
    ).scalar_one_or_none()
    if ShiJianXian is None:
        ShiJianXian = DramaTimeline(
            project_id=ZhuanJuXiangMu.id,
            episode_id=JuJi.id,
            items=items,
            status="draft",
            created_at=DangQianShiJian,
            updated_at=DangQianShiJian,
        )
        db.add(ShiJianXian)
    else:
        ShiJianXian.items = items
        ShiJianXian.updated_at = DangQianShiJian
    ZhuanJuXiangMu.updated_at = DangQianShiJian
    db.commit()
    db.refresh(ShiJianXian)
    return {
        "id": ShiJianXian.id,
        "episode_id": JuJi.id,
        "items": items,
        "duration_ms": ZongShiChangHaoMiao,
        "status": ShiJianXian.status,
    }


def get_timeline(
    db: Session, user: User, project_id: int, episode_id: int
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    ShiJianXian = db.execute(
        select(DramaTimeline).where(
            DramaTimeline.project_id == ZhuanJuXiangMu.id, DramaTimeline.episode_id == episode_id
        )
    ).scalar_one_or_none()
    if ShiJianXian is None:
        return {"episode_id": episode_id, "items": [], "duration_ms": 0, "status": "draft"}
    items = ShiJianXian.items or []
    return {
        "id": ShiJianXian.id,
        "episode_id": episode_id,
        "items": items,
        "duration_ms": sum(int(i.get("duration_ms") or 0) for i in items),
        "status": ShiJianXian.status,
    }


def export_episode(
    db: Session, user: User, project_id: int, episode_id: int
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    ShiJianXian = get_timeline(db, user, project_id, episode_id)
    items = ShiJianXian["items"]
    if not items:
        raise param_error("时间线为空，请先组装时间线")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AppError(50001, "服务器未安装 ffmpeg，暂不能导出", http_status=503)

    paths: list[Path] = []
    # 导出只处理本地 /static 文件；以后接 OSS/CDN，要么先下载到本地，要么改成对象存储侧合成。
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
        # 这里强制重编码成 H.264/AAC，而不是 -c copy：不同镜头的分辨率/编码可能不一致，
        # 直接拷流很容易花屏或音画不同步，导出成片宁可多花一点时间。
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
    duration_ms = ShiJianXian["duration_ms"]
    DangQianShiJian = _now()
    export = DramaExport(
        project_id=ZhuanJuXiangMu.id,
        episode_id=episode_id,
        url=url,
        duration_ms=duration_ms,
        size_bytes=out_path.stat().st_size,
        status="succeeded",
        created_at=DangQianShiJian,
    )
    db.add(export)
    timeline_row = db.execute(
        select(DramaTimeline).where(
            DramaTimeline.project_id == ZhuanJuXiangMu.id, DramaTimeline.episode_id == episode_id
        )
    ).scalar_one_or_none()
    if timeline_row:
        timeline_row.status = "exported"
        timeline_row.updated_at = DangQianShiJian
    ZhuanJuXiangMu.status = "done"
    ZhuanJuXiangMu.updated_at = DangQianShiJian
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
    ZhuanJuXiangMu = get_project(db, user, project_id)
    rows = db.execute(
        select(DramaExport)
        .where(DramaExport.project_id == ZhuanJuXiangMu.id)
        .order_by(DramaExport.id.desc())
    ).scalars()
    return [export_to_dict(e) for e in rows]


# ---------------------------------------------------------------- 预估 / 总览 / 流水线


def estimate_project(db: Session, user: User, project_id: int) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JingTouLieBiao = list(
        db.execute(
            select(DramaShot)
            .where(DramaShot.project_id == ZhuanJuXiangMu.id, DramaShot.status != "done")
            .order_by(DramaShot.id)
        ).scalars()
    )
    if not JingTouLieBiao:
        JingTouLieBiao = list(
            db.execute(select(DramaShot).where(DramaShot.project_id == ZhuanJuXiangMu.id)).scalars()
        )
    total = 0
    per_shot = 0
    for JingTou in JingTouLieBiao[:1]:
        MoXing = _video_model(db, ZhuanJuXiangMu, JingTou)
        params = {
            "prompt": JingTou.prompt or "镜头",
            "duration": int(JingTou.duration_sec or 5),
            "resolution": ZhuanJuXiangMu.default_resolution,
            "aspect_ratio": ZhuanJuXiangMu.aspect_ratio,
            "has_audio": False,
        }
        try:
            _, _, breakdown = tasks.estimate(db, MoXing.model_key, params)
            per_shot = breakdown.points
        except AppError:
            per_shot = 0
    total = per_shot * max(1, len(JingTouLieBiao))
    return {
        "shots": len(JingTouLieBiao),
        "per_shot_points": per_shot,
        "min_points": total,
        "max_points": total,
        "balance": _balance(db, user.id),
    }


def _balance(db: Session, user_id: int) -> int:
    from app.modules.credits import service as credits

    return int(credits.summary(db, user_id)["available_points"])


def overview(db: Session, user: User, project_id: int) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JuJiLieBiao = list(
        db.execute(
            select(DramaEpisode)
            .where(DramaEpisode.project_id == ZhuanJuXiangMu.id, DramaEpisode.is_deleted == 0)
            .order_by(DramaEpisode.episode_no)
        ).scalars()
    )
    JingTouLieBiao = list(
        db.execute(select(DramaShot).where(DramaShot.project_id == ZhuanJuXiangMu.id)).scalars()
    )
    ZiChanLieBiao = list(
        db.execute(select(DramaAsset).where(DramaAsset.project_id == ZhuanJuXiangMu.id)).scalars()
    )
    exports = db.execute(
        select(func.count())
        .select_from(DramaExport)
        .where(DramaExport.project_id == ZhuanJuXiangMu.id, DramaExport.status == "succeeded")
    ).scalar_one()
    done_shots = sum(1 for s in JingTouLieBiao if s.status == "done")
    confirmed_shots = sum(1 for s in JingTouLieBiao if s.confirm_status == "confirmed")
    parsed = bool(JuJiLieBiao) and all(e.parse_status == "succeeded" for e in JuJiLieBiao)
    approved = bool(JuJiLieBiao) and all(e.review_status == "approved" for e in JuJiLieBiao)
    storyboard_ready = bool(JingTouLieBiao) and all(e.storyboard_status == "confirmed" for e in JuJiLieBiao)

    def step_status(done: bool, started: bool = False) -> str:
        if done:
            return "succeeded"
        return "running" if started else "pending"

    steps = [
        {
            "key": "script",
            "name": "剧本设定",
            "status": step_status(parsed, bool(JuJiLieBiao)),
            "stats": {"episodes": len(JuJiLieBiao), "approved": approved},
            "hint": "解析剧本 → 分集审阅",
        },
        {
            "key": "assets",
            "name": "资产设定",
            "status": step_status(bool(ZiChanLieBiao), False),
            "stats": {
                "total": len(ZiChanLieBiao),
                "characters": sum(1 for a in ZiChanLieBiao if a.asset_type == "character"),
                "props": sum(1 for a in ZiChanLieBiao if a.asset_type == "prop"),
                "scenes": sum(1 for a in ZiChanLieBiao if a.asset_type == "scene"),
            },
            "hint": "至少创建 1 个角色 / 道具 / 场景",
        },
        {
            "key": "storyboard",
            "name": "分镜设计",
            "status": step_status(storyboard_ready, bool(JingTouLieBiao)),
            "stats": {
                "shots": len(JingTouLieBiao),
                "confirmed": confirmed_shots,
                "episodes_confirmed": sum(
                    1 for e in JuJiLieBiao if e.storyboard_status == "confirmed"
                ),
            },
            "hint": "确认分镜后进入制作",
        },
        {
            "key": "production",
            "name": "制作剪辑",
            "status": step_status(bool(JingTouLieBiao) and done_shots == len(JingTouLieBiao), done_shots > 0),
            "stats": {"done": done_shots, "total": len(JingTouLieBiao), "exports": int(exports)},
            "hint": "逐镜生成 → 时间线 → 导出",
        },
    ]
    return {
        "project": project_to_dict(ZhuanJuXiangMu, counts=_project_counts(db, ZhuanJuXiangMu.id)),
        "steps": steps,
        "episodes": [episode_to_dict(e) for e in JuJiLieBiao],
    }


def pipeline_state(db: Session, user: User, project_id: int) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    run = db.execute(
        select(DramaPipelineRun)
        .where(DramaPipelineRun.project_id == ZhuanJuXiangMu.id)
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
    ZhuanJuXiangMu = get_project(db, user, project_id)
    JuJiLieBiao = list(
        db.execute(
            select(DramaEpisode).where(
                DramaEpisode.project_id == ZhuanJuXiangMu.id, DramaEpisode.is_deleted == 0
            )
        ).scalars()
    )
    if not JuJiLieBiao:
        raise param_error("请先导入剧本再启动解析")
    # 一个项目同时只保留一条有效流水线；用户重新点“开始”时，旧的运行实例直接取消，避免两套步骤并行推进。
    db.query(DramaPipelineRun).filter(
        DramaPipelineRun.project_id == ZhuanJuXiangMu.id,
        DramaPipelineRun.status.in_(["running", "awaiting_review", "paused"]),
    ).update({"status": "canceled", "updated_at": _now()})
    DangQianShiJian = _now()
    run = DramaPipelineRun(
        project_id=ZhuanJuXiangMu.id,
        space_id=0,
        user_id=user.id,
        mode=mode if mode in ("auto", "auto_gate") else "auto_gate",
        status="running",
        current_step="script_parse",
        started_at=DangQianShiJian,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(run)
    db.flush()
    parse_step = DramaPipelineStep(
        run_id=run.id,
        project_id=ZhuanJuXiangMu.id,
        step_key="script_parse",
        step_name="剧本解析",
        status="running",
        attempt=1,
        started_at=DangQianShiJian,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(parse_step)
    db.flush()
    JieGuo = parse_project(db, user, ZhuanJuXiangMu.id)
    parse_step.status = "succeeded"
    parse_step.finished_at = _now()
    parse_step.updated_at = parse_step.finished_at
    story_step = DramaPipelineStep(
        run_id=run.id,
        project_id=ZhuanJuXiangMu.id,
        step_key="storyboard",
        step_name="分镜设计",
        status="awaiting_review",
        depends_on=[parse_step.id],
        attempt=1,
        started_at=DangQianShiJian,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(story_step)
    run.status = "awaiting_review" if run.mode == "auto_gate" else "running"
    run.current_step = "storyboard"
    run.updated_at = _now()
    db.commit()
    state = pipeline_state(db, user, ZhuanJuXiangMu.id)
    state["parse"] = JieGuo
    return state


def approve_pipeline_step(
    db: Session, user: User, project_id: int, step_key: str
) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    run = db.execute(
        select(DramaPipelineRun)
        .where(DramaPipelineRun.project_id == ZhuanJuXiangMu.id)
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
            project_id=ZhuanJuXiangMu.id,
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
    return pipeline_state(db, user, ZhuanJuXiangMu.id)


def cancel_pipeline(db: Session, user: User, project_id: int) -> dict[str, Any]:
    ZhuanJuXiangMu = get_project(db, user, project_id)
    run = db.execute(
        select(DramaPipelineRun)
        .where(
            DramaPipelineRun.project_id == ZhuanJuXiangMu.id,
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
    return pipeline_state(db, user, ZhuanJuXiangMu.id)
