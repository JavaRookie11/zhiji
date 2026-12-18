"""我的转绘（M5）：项目 → 剧集 → 资产 → 分镜 → 重绘视频。

转绘和普通生图不一样：用户先有一集原片，我们要从原片里拆出角色、道具、场景，
再按镜头逐段重绘，最后把分镜拼回去。这里先跑通同步闭环，资产提取和分镜反推目前是
确定性 mock（真实视频理解模型后续替换），但项目/剧集/资产/分镜的数据关系是完整的。

原片上传复用 studio.save_upload；分镜生成走统一任务系统；去字幕/超清复用 M3 的 ffmpeg。
"""

from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import not_found, param_error
from app.models.entities import (
    Asset,
    ModelRegistry,
    RedrawAsset,
    RedrawEpisode,
    RedrawProject,
    RedrawSegment,
    RedrawSegmentVideo,
    RedrawVoice,
    Task,
    User,
)
from app.modules.canvas import media
from app.modules.canvas.imaging import STATIC_DIR
from app.modules.tasks import service as tasks

MOCK_IMAGES = ["/static/mock/image-1.png", "/static/mock/image-2.png", "/static/mock/image-3.png"]
DEFAULT_VOICES = [
    {"voice_id": "mock_voice_warm", "name": "温柔女声", "remark": "适合旁白 / 女主", "sample_url": "/static/mock/audio-1.mp3"},
    {"voice_id": "mock_voice_deep", "name": "低沉男声", "remark": "适合男主 / 反派", "sample_url": "/static/mock/audio-1.mp3"},
    {"voice_id": "mock_voice_teen", "name": "少年音", "remark": "适合年轻角色", "sample_url": "/static/mock/audio-1.mp3"},
    {"voice_id": "mock_voice_narrator", "name": "纪录片旁白", "remark": "沉稳叙述", "sample_url": "/static/mock/audio-1.mp3"},
]
ASSET_TYPES = ("character", "prop", "scene", "frame")


def _now() -> datetime:
    return datetime.now()


def _project_stats(db: Session, ZhuanHuiXiangMu: RedrawProject) -> dict[str, int]:
    JuJiShu = db.execute(
        select(func.count())
        .select_from(RedrawEpisode)
        .where(RedrawEpisode.project_id == ZhuanHuiXiangMu.id)
    ).scalar_one()
    FenJingShu = db.execute(
        select(func.count())
        .select_from(RedrawSegment)
        .where(RedrawSegment.project_id == ZhuanHuiXiangMu.id)
    ).scalar_one()
    ShengChengZhong = db.execute(
        select(func.count())
        .select_from(RedrawSegment)
        .where(
            RedrawSegment.project_id == ZhuanHuiXiangMu.id,
            RedrawSegment.status == "generating",
        )
    ).scalar_one()
    YiWanCheng = db.execute(
        select(func.count())
        .select_from(RedrawSegment)
        .where(
            RedrawSegment.project_id == ZhuanHuiXiangMu.id,
            RedrawSegment.status == "done",
        )
    ).scalar_one()
    return {
        "episodes": int(JuJiShu),
        "segments": int(FenJingShu),
        "producing": int(ShengChengZhong),
        "done": int(YiWanCheng),
    }


def _refresh_project(db: Session, ZhuanHuiXiangMu: RedrawProject) -> None:
    TongJi = _project_stats(db, ZhuanHuiXiangMu)
    ZhuanHuiXiangMu.stats = TongJi
    # 分镜全部完成才算项目完成；只要有一个在生成或已完成，项目就处于制作中。
    if TongJi["segments"] and TongJi["done"] >= TongJi["segments"]:
        ZhuanHuiXiangMu.status = "done"
    elif TongJi["producing"] or TongJi["done"]:
        ZhuanHuiXiangMu.status = "producing"
    elif TongJi["episodes"]:
        ZhuanHuiXiangMu.status = "draft"
    ZhuanHuiXiangMu.updated_at = _now()


def _asset_url(db: Session, ZiChanId: int | None) -> str:
    if not ZiChanId:
        return ""
    ZiChan = db.get(Asset, ZiChanId)
    return ZiChan.url if ZiChan else ""


def _project_dict(db: Session, ZhuanHuiXiangMu: RedrawProject) -> dict[str, Any]:
    TongJi = ZhuanHuiXiangMu.stats or _project_stats(db, ZhuanHuiXiangMu)
    return {
        "id": ZhuanHuiXiangMu.id,
        "name": ZhuanHuiXiangMu.name,
        "cover_url": ZhuanHuiXiangMu.cover_url or "",
        "status": ZhuanHuiXiangMu.status,
        "stats": TongJi,
        "created_at": ZhuanHuiXiangMu.created_at,
        "updated_at": ZhuanHuiXiangMu.updated_at,
    }


def _episode_dict(db: Session, JuJi: RedrawEpisode) -> dict[str, Any]:
    YuanPian = (
        db.get(Asset, JuJi.source_video_asset_id) if JuJi.source_video_asset_id else None
    )
    return {
        "id": JuJi.id,
        "project_id": JuJi.project_id,
        "episode_no": JuJi.episode_no,
        "name": JuJi.name,
        "status": JuJi.status,
        "extract_status": JuJi.extract_status or "none",
        "source_video_asset_id": JuJi.source_video_asset_id,
        "source_video_url": YuanPian.url if YuanPian else "",
        "duration_ms": YuanPian.duration_ms if YuanPian else None,
        "created_at": JuJi.created_at,
        "updated_at": JuJi.updated_at,
    }


def _asset_dict(db: Session, ZiChan: RedrawAsset) -> dict[str, Any]:
    return {
        "id": ZiChan.id,
        "project_id": ZiChan.project_id,
        "episode_id": ZiChan.episode_id,
        "asset_type": ZiChan.asset_type,
        "name": ZiChan.name,
        "description": ZiChan.description or "",
        "image_asset_id": ZiChan.image_asset_id,
        "image_url": _asset_url(db, ZiChan.image_asset_id),
        "replace_image_asset_id": ZiChan.replace_image_asset_id,
        "replace_image_url": _asset_url(db, ZiChan.replace_image_asset_id),
        "voice_id": ZiChan.voice_id or "",
        "status": ZiChan.status,
        "meta": ZiChan.meta or {},
        "created_at": ZiChan.created_at,
        "updated_at": ZiChan.updated_at,
    }


def _segment_video(
    db: Session, FenJingId: int, current_only: bool = True
) -> RedrawSegmentVideo | None:
    YuJu = select(RedrawSegmentVideo).where(RedrawSegmentVideo.segment_id == FenJingId)
    if current_only:
        YuJu = YuJu.where(RedrawSegmentVideo.is_current == 1)
    YuJu = YuJu.order_by(RedrawSegmentVideo.id.desc())
    return db.execute(YuJu).scalars().first()


def _segment_dict(db: Session, FenJing: RedrawSegment) -> dict[str, Any]:
    DangQianBanBen = _segment_video(db, FenJing.id)
    ShiPinZiChan = (
        db.get(Asset, DangQianBanBen.video_asset_id)
        if DangQianBanBen and DangQianBanBen.video_asset_id
        else None
    )
    YuanPian = None
    if FenJing.source_video_url:
        YuanPian = db.execute(
            select(Asset)
            .where(Asset.url == FenJing.source_video_url)
            .order_by(Asset.id.desc())
        ).scalars().first()
    BanBenLieBiao = db.execute(
        select(RedrawSegmentVideo)
        .where(RedrawSegmentVideo.segment_id == FenJing.id)
        .order_by(RedrawSegmentVideo.id.desc())
    ).scalars().all()
    return {
        "id": FenJing.id,
        "project_id": FenJing.project_id,
        "episode_id": FenJing.episode_id,
        "sort_order": FenJing.sort_order,
        "source_video_url": FenJing.source_video_url
        or (YuanPian.url if YuanPian else ""),
        "start_ms": FenJing.start_ms,
        "end_ms": FenJing.end_ms,
        "prompt": FenJing.prompt or "",
        "prompt_version": FenJing.prompt_version,
        "refs": FenJing.refs or [],
        "video_settings": FenJing.video_settings or {},
        "use_source_video": bool(FenJing.use_source_video),
        "status": FenJing.status,
        "current_video_url": ShiPinZiChan.url if ShiPinZiChan else "",
        "current_video_asset_id": DangQianBanBen.video_asset_id if DangQianBanBen else None,
        "versions": [
            {
                "id": BanBen.id,
                "status": BanBen.status,
                "video_asset_id": BanBen.video_asset_id,
                "video_url": _asset_url(db, BanBen.video_asset_id),
                "is_current": bool(BanBen.is_current),
                "created_at": BanBen.created_at,
            }
            for BanBen in BanBenLieBiao
        ],
        "created_at": FenJing.created_at,
        "updated_at": FenJing.updated_at,
    }


# ---------------------------------------------------------------- 项目 / 统计


def list_projects(
    db: Session,
    user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    keyword: str | None = None,
) -> dict[str, Any]:
    YuJu = select(RedrawProject).where(
        RedrawProject.user_id == user.id, RedrawProject.is_deleted == 0
    )
    if status:
        YuJu = YuJu.where(RedrawProject.status == status)
    if keyword:
        YuJu = YuJu.where(RedrawProject.name.like(f"%{keyword}%"))
    ZongShu = db.execute(select(func.count()).select_from(YuJu.subquery())).scalar_one()
    LieBiao = db.execute(
        YuJu.order_by(RedrawProject.updated_at.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return {
        "items": [_project_dict(db, XiangMu) for XiangMu in LieBiao],
        "total": int(ZongShu),
        "page": page,
        "page_size": page_size,
    }


def create_project(
    db: Session, user: User, name: str, cover_url: str | None = None
) -> dict[str, Any]:
    DangQianShiJian = _now()
    ZhuanHuiXiangMu = RedrawProject(
        user_id=user.id,
        name=name.strip(),
        cover_url=cover_url,
        status="draft",
        stats={"episodes": 0, "segments": 0, "producing": 0, "done": 0},
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(ZhuanHuiXiangMu)
    db.commit()
    db.refresh(ZhuanHuiXiangMu)
    return _project_dict(db, ZhuanHuiXiangMu)


def get_project(db: Session, user: User, project_id: int) -> RedrawProject:
    ZhuanHuiXiangMu = db.get(RedrawProject, project_id)
    # 项目是转绘的根，所有子资源都靠它做归属校验；这里把越权和已删除一起拦住。
    if (
        ZhuanHuiXiangMu is None
        or ZhuanHuiXiangMu.is_deleted
        or ZhuanHuiXiangMu.user_id != user.id
    ):
        raise not_found("转绘项目不存在")
    return ZhuanHuiXiangMu


def project_detail(db: Session, user: User, project_id: int) -> dict[str, Any]:
    ZhuanHuiXiangMu = get_project(db, user, project_id)
    _refresh_project(db, ZhuanHuiXiangMu)
    db.commit()
    ShuJu = _project_dict(db, ZhuanHuiXiangMu)
    ShuJu["episodes"] = [
        _episode_dict(db, JuJi)
        for JuJi in db.execute(
            select(RedrawEpisode)
            .where(RedrawEpisode.project_id == ZhuanHuiXiangMu.id)
            .order_by(RedrawEpisode.episode_no, RedrawEpisode.id)
        ).scalars()
    ]
    return ShuJu


def patch_project(
    db: Session, user: User, project_id: int, payload: dict[str, Any]
) -> dict[str, Any]:
    ZhuanHuiXiangMu = get_project(db, user, project_id)
    if payload.get("name"):
        ZhuanHuiXiangMu.name = str(payload["name"]).strip()[:64]
    if "cover_url" in payload:
        ZhuanHuiXiangMu.cover_url = payload.get("cover_url")
    ZhuanHuiXiangMu.updated_at = _now()
    db.commit()
    return _project_dict(db, ZhuanHuiXiangMu)


def delete_project(db: Session, user: User, project_id: int) -> None:
    ZhuanHuiXiangMu = get_project(db, user, project_id)
    # 软删项目即可；剧集/分镜/资产先留着，避免误删后无法追溯，后续清理任务再物理删。
    ZhuanHuiXiangMu.is_deleted = 1
    ZhuanHuiXiangMu.updated_at = _now()
    db.commit()


def stats(db: Session, user: User) -> dict[str, Any]:
    XiangMuIdLieBiao = select(RedrawProject.id).where(
        RedrawProject.user_id == user.id, RedrawProject.is_deleted == 0
    )
    XiangMuShu = db.execute(
        select(func.count())
        .select_from(RedrawProject)
        .where(RedrawProject.user_id == user.id, RedrawProject.is_deleted == 0)
    ).scalar_one()
    JuJiShu = db.execute(
        select(func.count())
        .select_from(RedrawEpisode)
        .where(RedrawEpisode.project_id.in_(XiangMuIdLieBiao))
    ).scalar_one()
    FenJingShu = db.execute(
        select(func.count())
        .select_from(RedrawSegment)
        .where(RedrawSegment.project_id.in_(XiangMuIdLieBiao))
    ).scalar_one()
    ShengChengZhong = db.execute(
        select(func.count())
        .select_from(RedrawSegment)
        .where(
            RedrawSegment.project_id.in_(XiangMuIdLieBiao),
            RedrawSegment.status == "generating",
        )
    ).scalar_one()
    YiWanCheng = db.execute(
        select(func.count())
        .select_from(RedrawSegment)
        .where(
            RedrawSegment.project_id.in_(XiangMuIdLieBiao),
            RedrawSegment.status == "done",
        )
    ).scalar_one()
    return {
        "projects": int(XiangMuShu),
        "episodes": int(JuJiShu),
        "segments": int(FenJingShu),
        "producing": int(ShengChengZhong),
        "done": int(YiWanCheng),
    }


# ---------------------------------------------------------------- 剧集


def list_episodes(db: Session, user: User, project_id: int) -> list[dict[str, Any]]:
    ZhuanHuiXiangMu = get_project(db, user, project_id)
    return [
        _episode_dict(db, JuJi)
        for JuJi in db.execute(
            select(RedrawEpisode)
            .where(RedrawEpisode.project_id == ZhuanHuiXiangMu.id)
            .order_by(RedrawEpisode.episode_no, RedrawEpisode.id)
        ).scalars()
    ]


def create_episode(
    db: Session,
    user: User,
    project_id: int,
    *,
    name: str,
    source_video_asset_id: int,
) -> dict[str, Any]:
    ZhuanHuiXiangMu = get_project(db, user, project_id)
    YuanPian = db.get(Asset, source_video_asset_id)
    # 一集只能挂一个视频；这里必须校验素材归属和类型，防止把别人的图片当原片。
    if YuanPian is None or YuanPian.user_id != user.id or YuanPian.asset_type != "video":
        raise param_error("源视频不存在或不属于当前用户")
    ZuiDaJiHao = db.execute(
        select(func.coalesce(func.max(RedrawEpisode.episode_no), 0)).where(
            RedrawEpisode.project_id == ZhuanHuiXiangMu.id
        )
    ).scalar_one()
    DangQianShiJian = _now()
    JuJi = RedrawEpisode(
        project_id=ZhuanHuiXiangMu.id,
        user_id=user.id,
        episode_no=int(ZuiDaJiHao or 0) + 1,
        name=name.strip() or f"第 {int(ZuiDaJiHao or 0) + 1} 集",
        source_video_asset_id=YuanPian.id,
        status="uploaded",
        extract_status=None,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(JuJi)
    db.flush()
    if not ZhuanHuiXiangMu.cover_url:
        ZhuanHuiXiangMu.cover_url = YuanPian.thumbnail_url or ""
    _refresh_project(db, ZhuanHuiXiangMu)
    db.commit()
    db.refresh(JuJi)
    return _episode_dict(db, JuJi)


def get_episode(db: Session, user: User, episode_id: int) -> RedrawEpisode:
    JuJi = db.get(RedrawEpisode, episode_id)
    if JuJi is None:
        raise not_found("剧集不存在")
    get_project(db, user, JuJi.project_id)
    return JuJi


def patch_episode(
    db: Session, user: User, episode_id: int, payload: dict[str, Any]
) -> dict[str, Any]:
    JuJi = get_episode(db, user, episode_id)
    if payload.get("name"):
        JuJi.name = str(payload["name"]).strip()[:64]
    if "source_video_asset_id" in payload:
        YuanPian = db.get(Asset, int(payload["source_video_asset_id"]))
        if YuanPian is None or YuanPian.user_id != user.id:
            raise param_error("源视频不存在")
        JuJi.source_video_asset_id = YuanPian.id
        # 换原片等于整集重做：清掉旧的提取/分镜状态，避免拿旧资产去对新视频。
        JuJi.status = "uploaded"
        JuJi.extract_status = None
    JuJi.updated_at = _now()
    db.commit()
    return _episode_dict(db, JuJi)


def delete_episode(db: Session, user: User, episode_id: int) -> None:
    JuJi = get_episode(db, user, episode_id)
    ZhuanHuiXiangMu = get_project(db, user, JuJi.project_id)
    FenJingIdLieBiao = select(RedrawSegment.id).where(RedrawSegment.episode_id == JuJi.id)
    db.execute(
        delete(RedrawSegmentVideo).where(
            RedrawSegmentVideo.segment_id.in_(FenJingIdLieBiao)
        )
    )
    db.execute(delete(RedrawSegment).where(RedrawSegment.episode_id == JuJi.id))
    db.execute(delete(RedrawAsset).where(RedrawAsset.episode_id == JuJi.id))
    db.delete(JuJi)
    _refresh_project(db, ZhuanHuiXiangMu)
    db.commit()


# ---------------------------------------------------------------- 资产


def _new_mock_image(db: Session, user: User, index: int, name: str) -> Asset:
    DangQianShiJian = _now()
    ZiChan = Asset(
        space_id=0,
        user_id=user.id,
        source="derived",
        asset_type="image",
        url=MOCK_IMAGES[index % len(MOCK_IMAGES)],
        thumbnail_url=MOCK_IMAGES[index % len(MOCK_IMAGES)],
        prompt=name,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(ZiChan)
    db.flush()
    return ZiChan


def list_assets(
    db: Session,
    user: User,
    episode_id: int,
    *,
    asset_type: str | None = None,
    scope: str = "episode",
) -> list[dict[str, Any]]:
    JuJi = get_episode(db, user, episode_id)
    YuJu = select(RedrawAsset).where(RedrawAsset.project_id == JuJi.project_id)
    if scope == "episode":
        YuJu = YuJu.where(RedrawAsset.episode_id == JuJi.id)
    elif scope == "project":
        YuJu = YuJu.where(RedrawAsset.episode_id.is_(None))
    if asset_type:
        YuJu = YuJu.where(RedrawAsset.asset_type == asset_type)
    LieBiao = db.execute(
        YuJu.order_by(RedrawAsset.asset_type, RedrawAsset.id)
    ).scalars().all()
    return [_asset_dict(db, ZiChan) for ZiChan in LieBiao]


def create_asset(
    db: Session,
    user: User,
    episode_id: int,
    *,
    asset_type: str,
    name: str,
    description: str = "",
    image_asset_id: int | None = None,
) -> dict[str, Any]:
    if asset_type not in ASSET_TYPES:
        raise param_error("资产类型不支持")
    JuJi = get_episode(db, user, episode_id)
    if image_asset_id:
        XingXiangTu = db.get(Asset, image_asset_id)
        if XingXiangTu is None or XingXiangTu.user_id != user.id:
            raise param_error("形象图不存在")
    else:
        XingXiangTu = _new_mock_image(db, user, 0, name)
        image_asset_id = XingXiangTu.id
    DangQianShiJian = _now()
    ZiChan = RedrawAsset(
        project_id=JuJi.project_id,
        episode_id=JuJi.id,
        user_id=user.id,
        asset_type=asset_type,
        name=name.strip()[:64],
        description=description[:512],
        image_asset_id=image_asset_id,
        status="extracted",
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(ZiChan)
    db.flush()
    JuJi.status = "extracted"
    JuJi.extract_status = "succeeded"
    JuJi.updated_at = DangQianShiJian
    db.commit()
    db.refresh(ZiChan)
    return _asset_dict(db, ZiChan)


def get_asset(db: Session, user: User, asset_id: int) -> RedrawAsset:
    ZiChan = db.get(RedrawAsset, asset_id)
    if ZiChan is None:
        raise not_found("转绘资产不存在")
    get_project(db, user, ZiChan.project_id)
    return ZiChan


def patch_asset(
    db: Session, user: User, asset_id: int, payload: dict[str, Any]
) -> dict[str, Any]:
    ZiChan = get_asset(db, user, asset_id)
    for key in ("name", "description", "voice_id"):
        if key in payload and payload[key] is not None:
            setattr(ZiChan, key, str(payload[key])[:512])
    if payload.get("image_asset_id"):
        ZiChan.image_asset_id = int(payload["image_asset_id"])
    if payload.get("replace_image_asset_id"):
        ZiChan.replace_image_asset_id = int(payload["replace_image_asset_id"])
        ZiChan.status = "replaced"
    ZiChan.updated_at = _now()
    db.commit()
    return _asset_dict(db, ZiChan)


def delete_asset(db: Session, user: User, asset_id: int) -> None:
    ZiChan = get_asset(db, user, asset_id)
    db.delete(ZiChan)
    db.commit()


def extract_assets(db: Session, user: User, episode_id: int) -> dict[str, Any]:
    JuJi = get_episode(db, user, episode_id)
    YiYouZiChanShu = db.execute(
        select(func.count())
        .select_from(RedrawAsset)
        .where(RedrawAsset.episode_id == JuJi.id)
    ).scalar_one()
    if not YiYouZiChanShu:
        # 目前没有接视频理解模型，先按「主角 / 关键道具 / 主场景」生成三条固定资产；
        # 等真实模型接进来，这里只换数据来源，资产表结构不用动。
        ZiChanGuiGe = [
            ("character", "主角", "从原片提取的主要角色，保持发型与服装特征"),
            ("prop", "关键道具", "剧情中反复出现的道具"),
            ("scene", "主场景", "原片主要发生场景，保持空间与光影"),
        ]
        for XuHao, (asset_type, name, MiaoShu) in enumerate(ZiChanGuiGe):
            XingXiangTu = _new_mock_image(db, user, XuHao + 1, name)
            db.add(
                RedrawAsset(
                    project_id=JuJi.project_id,
                    episode_id=JuJi.id,
                    user_id=user.id,
                    asset_type=asset_type,
                    name=name,
                    description=MiaoShu,
                    image_asset_id=XingXiangTu.id,
                    status="extracted",
                    created_at=_now(),
                    updated_at=_now(),
                )
            )
    JuJi.extract_status = "succeeded"
    JuJi.status = "extracted"
    JuJi.updated_at = _now()
    _refresh_project(db, get_project(db, user, JuJi.project_id))
    db.commit()
    return {"status": "succeeded", "asset_count": int(YiYouZiChanShu) or 3}


def extract_status(db: Session, user: User, episode_id: int) -> dict[str, Any]:
    JuJi = get_episode(db, user, episode_id)
    ZiChanShu = db.execute(
        select(func.count())
        .select_from(RedrawAsset)
        .where(RedrawAsset.episode_id == JuJi.id)
    ).scalar_one()
    return {
        "status": JuJi.extract_status or "none",
        "asset_count": int(ZiChanShu),
        "episode_status": JuJi.status,
    }


def replace_asset(
    db: Session,
    user: User,
    asset_id: int,
    *,
    prompt: str | None = None,
    image_asset_id: int | None = None,
) -> dict[str, Any]:
    ZiChan = get_asset(db, user, asset_id)
    if image_asset_id:
        XingXiangTu = db.get(Asset, image_asset_id)
        if (
            XingXiangTu is None
            or XingXiangTu.user_id != user.id
            or XingXiangTu.asset_type != "image"
        ):
            raise param_error("替换图不存在")
    else:
        # 没上传替换图时，用 mock 图占位；角色和场景用不同底图，避免前端看起来像没换。
        TuPianXuHao = 1 if ZiChan.asset_type == "character" else 2
        XingXiangTu = _new_mock_image(
            db, user, TuPianXuHao, prompt or ZiChan.name
        )
        if prompt:
            XingXiangTu.prompt = prompt[:512]
    ZiChan.replace_image_asset_id = XingXiangTu.id
    ZiChan.status = "replaced"
    ZiChan.updated_at = _now()
    db.commit()
    return _asset_dict(db, ZiChan)


def asset_history(db: Session, user: User, asset_id: int) -> list[dict[str, Any]]:
    ZiChan = get_asset(db, user, asset_id)
    if not ZiChan.replace_image_asset_id:
        return []
    TiHuanTu = db.get(Asset, ZiChan.replace_image_asset_id)
    return [
        {
            "id": ZiChan.replace_image_asset_id,
            "url": TiHuanTu.url if TiHuanTu else "",
            "prompt": TiHuanTu.prompt if TiHuanTu else "",
            "status": ZiChan.status,
        }
    ]


def voice_library(db: Session, user: User) -> list[dict[str, Any]]:
    YinSeLieBiao = db.execute(
        select(RedrawVoice)
        .where(RedrawVoice.user_id == user.id)
        .order_by(RedrawVoice.id.desc())
    ).scalars().all()
    ZiYouYinSe = [
        {
            "id": YinSe.id,
            "name": YinSe.name,
            "voice_id": YinSe.voice_id or "",
            "sample_url": YinSe.sample_url or "",
            "remark": YinSe.remark or "",
            "source": YinSe.source,
        }
        for YinSe in YinSeLieBiao
    ]
    # 内置音色先作为 mock 库返回，用户自己上传的音色排在后面；前端只按列表渲染。
    return [
        {**YinSeXiang, "id": None, "source": "library"} for YinSeXiang in DEFAULT_VOICES
    ] + ZiYouYinSe


def create_voice(
    db: Session,
    user: User,
    *,
    name: str,
    voice_id: str | None = None,
    sample_url: str | None = None,
    remark: str | None = None,
) -> dict[str, Any]:
    YinSe = RedrawVoice(
        user_id=user.id,
        name=name.strip()[:64],
        voice_id=voice_id,
        sample_url=sample_url,
        remark=remark,
        source="local",
        created_at=_now(),
    )
    db.add(YinSe)
    db.commit()
    db.refresh(YinSe)
    return {
        "id": YinSe.id,
        "name": YinSe.name,
        "voice_id": YinSe.voice_id or "",
        "sample_url": YinSe.sample_url or "",
        "remark": YinSe.remark or "",
        "source": YinSe.source,
    }


# ---------------------------------------------------------------- 分镜


def _local_path(url: str) -> Path:
    text = url or ""
    if text.startswith("/static/"):
        return STATIC_DIR / text[len("/static/") :]
    return STATIC_DIR / text.lstrip("/")


def _video_duration_ms(url: str) -> int:
    try:
        path = _local_path(url)
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(path),
            ],
            timeout=15,
        )
        return max(1000, int(float(out.decode().strip() or "12") * 1000))
    except Exception:  # noqa: BLE001
        # 读不到时长时先按 12 秒处理，至少让用户能切出分镜；真实时长等 ffprobe 恢复后再纠正。
        return 12000


def storyboard(db: Session, user: User, episode_id: int) -> dict[str, Any]:
    JuJi = get_episode(db, user, episode_id)
    FenJingLieBiao = db.execute(
        select(RedrawSegment)
        .where(RedrawSegment.episode_id == JuJi.id)
        .order_by(RedrawSegment.sort_order, RedrawSegment.id)
    ).scalars().all()
    return {
        "episode": _episode_dict(db, JuJi),
        "segments": [_segment_dict(db, FenJing) for FenJing in FenJingLieBiao],
    }


def _default_video_settings(db: Session) -> dict[str, Any]:
    ShiPinMoXing = db.execute(
        select(ModelRegistry)
        .where(ModelRegistry.capability == "text_to_video", ModelRegistry.status == 1)
        .order_by(ModelRegistry.sort_order, ModelRegistry.id)
    ).scalars().first()
    NengLi = (ShiPinMoXing.capabilities or {}) if ShiPinMoXing else {}
    FenBianLvLieBiao = [str(x) for x in (NengLi.get("resolution_options") or ["720P"])]
    BiLiLieBiao = [str(x) for x in (NengLi.get("aspect_ratios") or ["9:16"])]
    return {
        "model_key": ShiPinMoXing.model_key if ShiPinMoXing else "mock-video",
        "resolution": FenBianLvLieBiao[0],
        "aspect_ratio": BiLiLieBiao[0],
        "duration": 5,
        "generate_audio": False,
        "use_source_video": True,
    }


def infer_segments(
    db: Session,
    user: User,
    episode_id: int,
    *,
    segment_seconds: int = 3,
    replace: bool = True,
) -> dict[str, Any]:
    JuJi = get_episode(db, user, episode_id)
    YuanPian = db.get(Asset, JuJi.source_video_asset_id) if JuJi.source_video_asset_id else None
    if YuanPian is None:
        raise param_error("请先上传原片")
    ShiPinShiChang = YuanPian.duration_ms or _video_duration_ms(YuanPian.url)
    ShiPinShiChang = max(1000, int(ShiPinShiChang))
    if replace:
        FenJingIdLieBiao = select(RedrawSegment.id).where(
            RedrawSegment.episode_id == JuJi.id
        )
        db.execute(
            delete(RedrawSegmentVideo).where(
                RedrawSegmentVideo.segment_id.in_(FenJingIdLieBiao)
            )
        )
        db.execute(delete(RedrawSegment).where(RedrawSegment.episode_id == JuJi.id))
    QieDuanShiChang = max(1000, int(segment_seconds) * 1000)
    FenJingShu = max(1, min(60, (ShiPinShiChang + QieDuanShiChang - 1) // QieDuanShiChang))
    ZiChanLieBiao = db.execute(
        select(RedrawAsset).where(RedrawAsset.episode_id == JuJi.id)
    ).scalars().all()
    JiaoSe = next((ZiChan for ZiChan in ZiChanLieBiao if ZiChan.asset_type == "character"), None)
    ChangJing = next((ZiChan for ZiChan in ZiChanLieBiao if ZiChan.asset_type == "scene"), None)
    ShiPinCanShu = _default_video_settings(db)
    DangQianShiJian = _now()
    for i in range(FenJingShu):
        QiShiShiJian = i * QieDuanShiChang
        JieShuShiJian = min(ShiPinShiChang, (i + 1) * QieDuanShiChang)
        # 提示词故意把「保持原片动作/运镜」写死，重绘模型才会保留表演，只换角色和场景。
        TiShiCi = (
            f"第 {i + 1} 镜（{QiShiShiJian / 1000:.1f}s–{JieShuShiJian / 1000:.1f}s）：保持原片人物动作与运镜，"
            f"场景为{ChangJing.name if ChangJing else '原片场景'}，角色为{JiaoSe.name if JiaoSe else '原片角色'}，"
            "画面风格统一，光影自然。"
        )
        FenJing = RedrawSegment(
            project_id=JuJi.project_id,
            episode_id=JuJi.id,
            user_id=user.id,
            sort_order=i + 1,
            source_video_url=YuanPian.url,
            start_ms=QiShiShiJian,
            end_ms=JieShuShiJian,
            prompt=TiShiCi,
            prompt_version=1,
            refs=[
                {"asset_id": ZiChan.id, "kind": ZiChan.asset_type}
                for ZiChan in ZiChanLieBiao
            ][:8],
            video_settings={
                **ShiPinCanShu,
                "duration": max(
                    1, min(10, (JieShuShiJian - QiShiShiJian + 999) // 1000)
                ),
            },
            use_source_video=1,
            status="ready",
            created_at=DangQianShiJian,
            updated_at=DangQianShiJian,
        )
        db.add(FenJing)
    JuJi.status = "storyboard"
    JuJi.updated_at = DangQianShiJian
    _refresh_project(db, get_project(db, user, JuJi.project_id))
    db.commit()
    return storyboard(db, user, JuJi.id)


def create_segment(
    db: Session,
    user: User,
    episode_id: int,
    *,
    prompt: str = "",
    start_ms: int | None = None,
    end_ms: int | None = None,
    source_video_url: str | None = None,
) -> dict[str, Any]:
    JuJi = get_episode(db, user, episode_id)
    YuanPian = db.get(Asset, JuJi.source_video_asset_id) if JuJi.source_video_asset_id else None
    ZuiDaPaiXu = db.execute(
        select(func.coalesce(func.max(RedrawSegment.sort_order), 0)).where(
            RedrawSegment.episode_id == JuJi.id
        )
    ).scalar_one()
    DangQianShiJian = _now()
    FenJing = RedrawSegment(
        project_id=JuJi.project_id,
        episode_id=JuJi.id,
        user_id=user.id,
        sort_order=int(ZuiDaPaiXu or 0) + 1,
        source_video_url=source_video_url or (YuanPian.url if YuanPian else ""),
        start_ms=start_ms,
        end_ms=end_ms,
        prompt=prompt or "空白分镜",
        prompt_version=1,
        refs=[],
        video_settings=_default_video_settings(db),
        use_source_video=1,
        status="ready",
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(FenJing)
    db.flush()
    _refresh_project(db, get_project(db, user, JuJi.project_id))
    db.commit()
    return _segment_dict(db, FenJing)


def get_segment(db: Session, user: User, segment_id: int) -> RedrawSegment:
    FenJing = db.get(RedrawSegment, segment_id)
    if FenJing is None:
        raise not_found("分镜不存在")
    get_project(db, user, FenJing.project_id)
    return FenJing


def patch_segment(
    db: Session, user: User, segment_id: int, payload: dict[str, Any]
) -> dict[str, Any]:
    FenJing = get_segment(db, user, segment_id)
    if "prompt" in payload:
        FenJing.prompt = str(payload["prompt"])[:4000]
        # 提示词改一次版本就加一，方便后面追溯「这个镜头当时用的哪版描述」。
        FenJing.prompt_version = int(FenJing.prompt_version or 1) + 1
    if "refs" in payload:
        FenJing.refs = payload["refs"] or []
    if "video_settings" in payload:
        FenJing.video_settings = {
            **(FenJing.video_settings or {}),
            **(payload["video_settings"] or {}),
        }
    if "source_video_url" in payload:
        FenJing.source_video_url = payload["source_video_url"]
    if "use_source_video" in payload:
        FenJing.use_source_video = 1 if payload["use_source_video"] else 0
    if "start_ms" in payload:
        FenJing.start_ms = int(payload["start_ms"])
    if "end_ms" in payload:
        FenJing.end_ms = int(payload["end_ms"])
    FenJing.updated_at = _now()
    db.commit()
    return _segment_dict(db, FenJing)


def delete_segment(db: Session, user: User, segment_id: int) -> None:
    FenJing = get_segment(db, user, segment_id)
    ZhuanHuiXiangMu = get_project(db, user, FenJing.project_id)
    db.execute(
        delete(RedrawSegmentVideo).where(
            RedrawSegmentVideo.segment_id == FenJing.id
        )
    )
    db.delete(FenJing)
    _refresh_project(db, ZhuanHuiXiangMu)
    db.commit()


def sort_segment(
    db: Session, user: User, segment_id: int, direction: str
) -> dict[str, Any]:
    FenJing = get_segment(db, user, segment_id)
    TongJiFenJing = db.execute(
        select(RedrawSegment)
        .where(RedrawSegment.episode_id == FenJing.episode_id)
        .order_by(RedrawSegment.sort_order, RedrawSegment.id)
    ).scalars().all()
    DangQianWeiZhi = next(
        (i for i, s in enumerate(TongJiFenJing) if s.id == FenJing.id), -1
    )
    if DangQianWeiZhi < 0:
        raise not_found("分镜不存在")
    JiaoHuanWeiZhi = DangQianWeiZhi - 1 if direction == "up" else DangQianWeiZhi + 1
    if JiaoHuanWeiZhi < 0 or JiaoHuanWeiZhi >= len(TongJiFenJing):
        return _segment_dict(db, FenJing)
    a, b = TongJiFenJing[DangQianWeiZhi], TongJiFenJing[JiaoHuanWeiZhi]
    a.sort_order, b.sort_order = b.sort_order, a.sort_order
    a.updated_at = b.updated_at = _now()
    db.commit()
    return _segment_dict(db, FenJing)


def _video_model(db: Session) -> ModelRegistry:
    ShiPinMoXing = db.execute(
        select(ModelRegistry)
        .where(ModelRegistry.capability == "text_to_video", ModelRegistry.status == 1)
        .order_by(ModelRegistry.sort_order, ModelRegistry.id)
    ).scalars().first()
    if ShiPinMoXing is None:
        raise param_error("没有可用的视频模型")
    return ShiPinMoXing


def generate_segment(db: Session, user: User, FenJing: RedrawSegment) -> dict[str, Any]:
    ZhuanHuiXiangMu = get_project(db, user, FenJing.project_id)
    if FenJing.status == "generating":
        raise param_error("该分镜正在生成中")
    ShiPinMoXing = _video_model(db)
    ShiPinCanShu = FenJing.video_settings or {}
    NengLi = ShiPinMoXing.capabilities or {}
    FenBianLvLieBiao = [str(x) for x in (NengLi.get("resolution_options") or [])]
    FenBianLv = (
        ShiPinCanShu.get("resolution")
        if ShiPinCanShu.get("resolution") in FenBianLvLieBiao
        else (FenBianLvLieBiao[0] if FenBianLvLieBiao else "720P")
    )
    BiLiLieBiao = [str(x) for x in (NengLi.get("aspect_ratios") or [])]
    HuaMianBiLi = (
        ShiPinCanShu.get("aspect_ratio")
        if ShiPinCanShu.get("aspect_ratio") in BiLiLieBiao
        else (BiLiLieBiao[0] if BiLiLieBiao else "9:16")
    )
    ShiChangLieBiao = [
        int(x) for x in (NengLi.get("durations") or []) if str(x).isdigit()
    ]
    QiWangShiChang = int(ShiPinCanShu.get("duration") or 5)
    ShiChang = (
        QiWangShiChang
        if not ShiChangLieBiao or QiWangShiChang in ShiChangLieBiao
        else min(ShiChangLieBiao, key=lambda x: abs(x - QiWangShiChang))
    )
    CanKaoTuIdLieBiao: list[int] = []
    for CanKaoXiang in FenJing.refs or []:
        if not isinstance(CanKaoXiang, dict):
            continue
        ZiChanId = int(CanKaoXiang.get("asset_id") or 0)
        ZiChan = db.get(RedrawAsset, ZiChanId) if ZiChanId else None
        if ZiChan is None:
            continue
        # 优先用替换后的形象图；没替换过才退回原图，保证重绘用的是用户确认过的资产。
        XingXiangTuId = ZiChan.replace_image_asset_id or ZiChan.image_asset_id
        if XingXiangTuId:
            CanKaoTuIdLieBiao.append(XingXiangTuId)
    CanKaoTuLieBiao = (
        studio_resolve(db, user, CanKaoTuIdLieBiao[:4]) if CanKaoTuIdLieBiao else []
    )
    RenWuCanShu: dict[str, Any] = {
        "prompt": FenJing.prompt or "重绘分镜",
        "duration": ShiChang,
        "resolution": FenBianLv,
        "aspect_ratio": HuaMianBiLi,
        "has_audio": bool(ShiPinCanShu.get("generate_audio")),
        "is_video_edit": True,
        "has_reference_video": bool(FenJing.use_source_video),
        "reference_image_count": len(CanKaoTuLieBiao),
        "redraw_segment_id": FenJing.id,
        "episode_id": FenJing.episode_id,
    }
    if CanKaoTuLieBiao:
        RenWuCanShu["reference_assets"] = CanKaoTuLieBiao
    RenWu, ShiFouXinJian = tasks.create_task(
        db,
        user=user,
        biz_type="video",
        model_key=ShiPinMoXing.model_key,
        params=RenWuCanShu,
        project_type="redraw",
        project_id=ZhuanHuiXiangMu.id,
    )
    FenJing.status = "generating"
    FenJing.updated_at = _now()
    _refresh_project(db, ZhuanHuiXiangMu)
    db.commit()
    return {
        "task_no": RenWu.task_no,
        "status": RenWu.status,
        "estimated_points": RenWu.estimated_points,
        "created": ShiFouXinJian,
        "segment_id": FenJing.id,
    }


def studio_resolve(
    db: Session, user: User, ZiChanIdLieBiao: list[int]
) -> list[dict[str, Any]]:
    from app.modules.studio import service as studio

    return studio.resolve_reference_assets(
        db, user, ZiChanIdLieBiao, expected_type="image"
    )


def generate_status(db: Session, user: User, segment_id: int) -> dict[str, Any]:
    FenJing = get_segment(db, user, segment_id)
    DangQianBanBen = _segment_video(db, FenJing.id)
    RenWu = (
        db.get(Task, DangQianBanBen.task_id)
        if DangQianBanBen and DangQianBanBen.task_id
        else None
    )
    return {
        "segment_id": FenJing.id,
        "status": FenJing.status,
        "task_no": RenWu.task_no if RenWu else "",
        "task_status": RenWu.status if RenWu else "",
        "video_url": _asset_url(db, DangQianBanBen.video_asset_id)
        if DangQianBanBen
        else "",
        "versions": _segment_dict(db, FenJing)["versions"],
    }


def cancel_generate(db: Session, user: User, segment_id: int) -> dict[str, Any]:
    FenJing = get_segment(db, user, segment_id)
    DangQianBanBen = db.execute(
        select(RedrawSegmentVideo)
        .where(RedrawSegmentVideo.segment_id == FenJing.id)
        .order_by(RedrawSegmentVideo.id.desc())
    ).scalars().first()
    RenWu = (
        db.get(Task, DangQianBanBen.task_id)
        if DangQianBanBen and DangQianBanBen.task_id
        else None
    )
    if RenWu and RenWu.status not in ("succeeded", "failed", "canceled", "timeout"):
        tasks.cancel_task(db, user, RenWu.task_no)
    FenJing.status = "ready" if FenJing.status == "generating" else FenJing.status
    FenJing.updated_at = _now()
    db.commit()
    return _segment_dict(db, FenJing)


def on_task_succeeded(
    db: Session, RenWu: Task, SuCaiLieBiao: list[dict[str, Any]]
) -> None:
    FenJingId = (RenWu.params or {}).get("redraw_segment_id")
    if not FenJingId or not SuCaiLieBiao:
        return
    FenJing = db.get(RedrawSegment, int(FenJingId))
    if FenJing is None:
        return
    ShiPinSuCai = next(
        (SuCai for SuCai in SuCaiLieBiao if SuCai.get("asset_type") == "video"),
        SuCaiLieBiao[0],
    )
    DangQianShiJian = _now()
    db.query(RedrawSegmentVideo).filter(
        RedrawSegmentVideo.segment_id == FenJing.id
    ).update({"is_current": 0})
    db.add(
        RedrawSegmentVideo(
            segment_id=FenJing.id,
            task_id=RenWu.id,
            video_asset_id=ShiPinSuCai.get("id"),
            status="done",
            is_current=1,
            meta={"prompt": (RenWu.params or {}).get("prompt")},
            created_at=DangQianShiJian,
        )
    )
    FenJing.status = "done"
    FenJing.updated_at = DangQianShiJian
    JuJi = db.get(RedrawEpisode, FenJing.episode_id)
    if JuJi:
        WeiWanChengShu = db.execute(
            select(func.count())
            .select_from(RedrawSegment)
            .where(
                RedrawSegment.episode_id == JuJi.id,
                RedrawSegment.status != "done",
            )
        ).scalar_one()
        JuJi.status = "done" if WeiWanChengShu == 0 else "generating"
        JuJi.updated_at = DangQianShiJian
    ZhuanHuiXiangMu = db.get(RedrawProject, FenJing.project_id)
    if ZhuanHuiXiangMu:
        _refresh_project(db, ZhuanHuiXiangMu)


def on_task_failed(db: Session, RenWu: Task) -> None:
    FenJingId = (RenWu.params or {}).get("redraw_segment_id")
    if not FenJingId:
        return
    FenJing = db.get(RedrawSegment, int(FenJingId))
    if FenJing is None:
        return
    YiYouBanBenShu = db.execute(
        select(func.count())
        .select_from(RedrawSegmentVideo)
        .where(RedrawSegmentVideo.segment_id == FenJing.id)
    ).scalar_one()
    # 如果之前已经生成过可用版本，这次失败不要把分镜打回 failed，保留旧版本继续用。
    FenJing.status = "done" if YiYouBanBenShu else "failed"
    FenJing.updated_at = _now()


# ---------------------------------------------------------------- 去字幕 / 超清


def process_source(
    db: Session,
    user: User,
    segment_id: int,
    operation: str,
) -> dict[str, Any]:
    FenJing = get_segment(db, user, segment_id)
    JuJi = db.get(RedrawEpisode, FenJing.episode_id)
    if JuJi is None or not JuJi.source_video_asset_id:
        raise param_error("该分镜没有源视频")
    ChuLiJieGuo = media.process(
        db,
        user,
        asset_id=JuJi.source_video_asset_id,
        operation="subtitle-erase" if operation == "subtitle_erase" else operation,
    )
    ChuLiSuCai = (ChuLiJieGuo.get("assets") or [{}])[0]
    if ChuLiSuCai.get("url"):
        FenJing.source_video_url = ChuLiSuCai["url"]
        FenJing.updated_at = _now()
        db.commit()
    return {
        **ChuLiJieGuo,
        "url": ChuLiSuCai.get("url"),
        "asset": ChuLiSuCai,
    }


# ---------------------------------------------------------------- 预设


def export_preset(db: Session, user: User, project_id: int) -> dict[str, Any]:
    ZhuanHuiXiangMu = get_project(db, user, project_id)
    ZiChanLieBiao = db.execute(
        select(RedrawAsset).where(RedrawAsset.project_id == ZhuanHuiXiangMu.id)
    ).scalars().all()
    FenJingLieBiao = db.execute(
        select(RedrawSegment).where(RedrawSegment.project_id == ZhuanHuiXiangMu.id)
    ).scalars().all()
    return {
        "version": 1,
        "project": ZhuanHuiXiangMu.name,
        "assets": [
            {
                "asset_type": ZiChan.asset_type,
                "name": ZiChan.name,
                "description": ZiChan.description,
                "image_url": _asset_url(db, ZiChan.image_asset_id),
                "replace_image_url": _asset_url(db, ZiChan.replace_image_asset_id),
                "voice_id": ZiChan.voice_id,
            }
            for ZiChan in ZiChanLieBiao
        ],
        "segments": [
            {
                "sort_order": FenJing.sort_order,
                "prompt": FenJing.prompt,
                "video_settings": FenJing.video_settings,
                "use_source_video": bool(FenJing.use_source_video),
            }
            for FenJing in FenJingLieBiao
        ],
    }
