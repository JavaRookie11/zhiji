"""我的画布：项目、画布图、版本、编辑锁、画布内生成和资产库。

画布图整图存 `canvases.graph`（JSON：`{nodes, edges, viewport}`），用 `version` 做乐观锁；
节点类型由 `canvas_node_types` 表下发，前端按 schema 渲染，新增节点类型不用改前端。
画布允许“节点很多但线不能乱连”：保存前会校验悬空连线、自环、节点/连线数量和总大小，
超过上限直接拒绝，避免一个坏请求把整张图写坏。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import PRECONDITION_FAILED, PROJECT_NOT_FOUND, AppError, not_found, param_error
from app.models.entities import (
    Asset,
    AssetFolder,
    AssetTag,
    AssetTagRelation,
    Canvas,
    CanvasNodeType,
    CanvasProject,
    CanvasVersion,
    Task,
    User,
)
from app.modules.studio import service as studio
from app.modules.tasks import service as tasks

GRAPH_EMPTY: dict[str, Any] = {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "zoom": 1}}
MAX_NODES = 500
MAX_EDGES = 1000
MAX_GRAPH_BYTES = 4 * 1024 * 1024
VERSION_KEEP = 30
LOCK_TTL_SECONDS = 120


# ---------------------------------------------------------------- 序列化


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def project_to_dict(p: CanvasProject) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description or "",
        "cover_url": p.cover_url,
        "canvas_count": p.canvas_count,
        "last_canvas_id": p.last_canvas_id,
        "last_edited_at": _iso(p.last_edited_at),
        "created_at": _iso(p.created_at),
    }


def canvas_to_dict(c: Canvas, *, with_graph: bool = False) -> dict[str, Any]:
    data = {
        "id": c.id,
        "project_id": c.project_id,
        "name": c.name,
        "cover_url": c.cover_url,
        "sort_order": c.sort_order,
        "version": c.version,
        "node_count": c.node_count,
        "edge_count": c.edge_count,
        "updated_at": _iso(c.updated_at),
        "created_at": _iso(c.created_at),
        "locked": bool(c.lock_owner and c.lock_expires_at and c.lock_expires_at > datetime.now()),
        "lock_owner": c.lock_owner,
    }
    if with_graph:
        data["graph"] = c.graph or GRAPH_EMPTY
    return data


def node_type_to_dict(t: CanvasNodeType) -> dict[str, Any]:
    return {
        "type_key": t.type_key,
        "category": t.category,
        "display_name": t.display_name,
        "icon": t.icon,
        "description": t.description,
        "capability": t.capability,
        "input_schema": t.input_schema,
        "output_schema": t.output_schema,
        "handles": t.handles or [],
        "pricing_api": t.pricing_api,
        "sort_order": t.sort_order,
    }


# ---------------------------------------------------------------- 项目


def list_projects(
    db: Session,
    user: User,
    *,
    keyword: str | None = None,
    sort: str = "last_edited",
    order: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    conditions = [CanvasProject.user_id == user.id, CanvasProject.is_deleted == 0]
    if keyword:
        conditions.append(CanvasProject.name.like(f"%{keyword.strip()}%"))
    YuJu = select(CanvasProject).where(*conditions)
    sort_col = CanvasProject.created_at if sort == "created_at" else CanvasProject.last_edited_at
    YuJu = YuJu.order_by(sort_col.asc() if order == "asc" else sort_col.desc())
    LieBiao = list(db.execute(YuJu.offset((page - 1) * page_size).limit(page_size)).scalars())
    total = db.execute(
        select(func.count()).select_from(CanvasProject).where(*conditions)
    ).scalar_one()
    return {
        "items": [project_to_dict(p) for p in LieBiao],
        "page": page,
        "page_size": page_size,
        "total": int(total),
    }


def get_project(db: Session, user: User, project_id: int) -> CanvasProject:
    HuaBuXiangMu = db.execute(
        select(CanvasProject).where(
            CanvasProject.id == project_id,
            CanvasProject.user_id == user.id,
            CanvasProject.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if HuaBuXiangMu is None:
        raise AppError(PROJECT_NOT_FOUND, "画布项目不存在", http_status=404)
    return HuaBuXiangMu


def create_project(db: Session, user: User, *, name: str, description: str = "") -> tuple[CanvasProject, Canvas]:
    name = (name or "").strip()
    if not (1 <= len(name) <= 40):
        raise param_error("项目名称需为 1–40 字")
    if len(description or "") > 200:
        raise param_error("项目描述不能超过 200 字")
    DangQianShiJian = datetime.now()
    HuaBuXiangMu = CanvasProject(
        space_id=0,
        user_id=user.id,
        name=name,
        description=description or "",
        canvas_count=1,
        last_edited_at=DangQianShiJian,
        is_deleted=0,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(HuaBuXiangMu)
    db.flush()
    HuaBu = Canvas(
        project_id=HuaBuXiangMu.id,
        space_id=0,
        user_id=user.id,
        name="画布 1",
        sort_order=0,
        version=1,
        graph=json.loads(json.dumps(GRAPH_EMPTY)),
        node_count=0,
        edge_count=0,
        is_deleted=0,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(HuaBu)
    db.flush()
    HuaBuXiangMu.last_canvas_id = HuaBu.id
    db.commit()
    db.refresh(HuaBuXiangMu)
    db.refresh(HuaBu)
    return HuaBuXiangMu, HuaBu


def patch_project(
    db: Session,
    user: User,
    project_id: int,
    *,
    name: str | None = None,
    description: str | None = None,
    cover_url: str | None = None,
) -> CanvasProject:
    HuaBuXiangMu = get_project(db, user, project_id)
    if name is not None:
        name = name.strip()
        if not (1 <= len(name) <= 40):
            raise param_error("项目名称需为 1–40 字")
        HuaBuXiangMu.name = name
    if description is not None:
        if len(description) > 200:
            raise param_error("项目描述不能超过 200 字")
        HuaBuXiangMu.description = description
    if cover_url is not None:
        HuaBuXiangMu.cover_url = cover_url or None
    HuaBuXiangMu.updated_at = datetime.now()
    db.commit()
    db.refresh(HuaBuXiangMu)
    return HuaBuXiangMu


def delete_project(db: Session, user: User, project_id: int) -> None:
    HuaBuXiangMu = get_project(db, user, project_id)
    DangQianShiJian = datetime.now()
    HuaBuXiangMu.is_deleted = 1
    HuaBuXiangMu.updated_at = DangQianShiJian
    for HuaBu in db.execute(
        select(Canvas).where(Canvas.project_id == HuaBuXiangMu.id, Canvas.is_deleted == 0)
    ).scalars():
        HuaBu.is_deleted = 1
        HuaBu.updated_at = DangQianShiJian
    db.commit()


# ---------------------------------------------------------------- 画布


def list_canvases(db: Session, user: User, project_id: int) -> list[dict[str, Any]]:
    HuaBuXiangMu = get_project(db, user, project_id)
    LieBiao = list(
        db.execute(
            select(Canvas)
            .where(Canvas.project_id == HuaBuXiangMu.id, Canvas.is_deleted == 0)
            .order_by(Canvas.sort_order, Canvas.id)
        ).scalars()
    )
    return [canvas_to_dict(c) for c in LieBiao]


def create_canvas(db: Session, user: User, project_id: int, *, name: str | None = None) -> Canvas:
    HuaBuXiangMu = get_project(db, user, project_id)
    DangQianShiJian = datetime.now()
    count = db.execute(
        select(func.count())
        .select_from(Canvas)
        .where(Canvas.project_id == HuaBuXiangMu.id, Canvas.is_deleted == 0)
    ).scalar_one()
    HuaBu = Canvas(
        project_id=HuaBuXiangMu.id,
        space_id=0,
        user_id=user.id,
        name=(name or f"画布 {int(count) + 1}").strip()[:64] or f"画布 {int(count) + 1}",
        sort_order=int(count),
        version=1,
        graph=json.loads(json.dumps(GRAPH_EMPTY)),
        node_count=0,
        edge_count=0,
        is_deleted=0,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(HuaBu)
    db.flush()
    HuaBuXiangMu.canvas_count = int(count) + 1
    HuaBuXiangMu.last_canvas_id = HuaBu.id
    HuaBuXiangMu.last_edited_at = DangQianShiJian
    HuaBuXiangMu.updated_at = DangQianShiJian
    db.commit()
    db.refresh(HuaBu)
    return HuaBu


def get_canvas(db: Session, user: User, project_id: int, canvas_id: int) -> Canvas:
    HuaBuXiangMu = get_project(db, user, project_id)
    HuaBu = db.execute(
        select(Canvas).where(
            Canvas.id == canvas_id, Canvas.project_id == HuaBuXiangMu.id, Canvas.is_deleted == 0
        )
    ).scalar_one_or_none()
    if HuaBu is None:
        raise not_found("画布不存在")
    return HuaBu


def _lock_canvas(db: Session, project_id: int, canvas_id: int) -> Canvas:
    """按 id 加行锁读画布。写版本 / 抢编辑锁前用，避免并发请求都拿旧快照通过检查。"""
    HuaBu = db.execute(
        select(Canvas)
        .where(
            Canvas.id == canvas_id,
            Canvas.project_id == project_id,
            Canvas.is_deleted == 0,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if HuaBu is None:
        raise not_found("画布不存在")
    return HuaBu


def _validate_graph(graph: Any) -> tuple[dict[str, Any], int, int, str | None]:
    if not isinstance(graph, dict):
        raise param_error("graph 必须是对象")
    JieDianLieBiao = graph.get("nodes")
    LianXianLieBiao = graph.get("edges")
    if not isinstance(JieDianLieBiao, list) or not isinstance(LianXianLieBiao, list):
        raise param_error("graph.nodes / graph.edges 必须是数组")
    if len(JieDianLieBiao) > MAX_NODES:
        raise param_error(f"单画布节点不能超过 {MAX_NODES} 个")
    if len(LianXianLieBiao) > MAX_EDGES:
        raise param_error(f"单画布连线不能超过 {MAX_EDGES} 条")
    # 连线的两端必须都在当前图里；悬空线会让前端渲染时找不到锚点，直接拒掉。
    node_ids = {str(n.get("id")) for n in JieDianLieBiao if isinstance(n, dict) and n.get("id") is not None}
    for e in LianXianLieBiao:
        if not isinstance(e, dict):
            raise param_error("连线格式不正确")
        if str(e.get("source")) not in node_ids or str(e.get("target")) not in node_ids:
            raise param_error("连线必须指向画布内已存在的节点")
        if str(e.get("source")) == str(e.get("target")):
            raise param_error("不允许节点自环")
    payload = {**graph, "viewport": graph.get("viewport") or {"x": 0, "y": 0, "zoom": 1}}
    if len(json.dumps(payload, ensure_ascii=False)) > MAX_GRAPH_BYTES:
        raise param_error("画布数据过大")
    cover = _first_image_url(JieDianLieBiao)
    return payload, len(JieDianLieBiao), len(LianXianLieBiao), cover


def _first_image_url(JieDianLieBiao: list[Any]) -> str | None:
    for n in JieDianLieBiao:
        if not isinstance(n, dict):
            continue
        data = n.get("data") or {}
        for key in ("result_url", "url", "cover_url"):
            url = data.get(key)
            if isinstance(url, str) and url:
                return url
    return None


def save_canvas(
    db: Session,
    user: User,
    project_id: int,
    canvas_id: int,
    *,
    graph: Any,
    version: int,
    snapshot: bool = False,
) -> Canvas:
    HuaBuXiangMu = get_project(db, user, project_id)
    HuaBu = _lock_canvas(db, project_id, canvas_id)
    if int(version) != HuaBu.version:
        # 乐观锁：前端拿的是旧版本就说明别处已经改过，宁可让它刷新合并，也不能后写覆盖先写。
        raise AppError(
            PRECONDITION_FAILED,
            "画布已在别处更新，请刷新后重试",
            http_status=409,
            data={"version": HuaBu.version},
        )
    payload, node_count, edge_count, cover = _validate_graph(graph)
    DangQianShiJian = datetime.now()
    HuaBu.graph = payload
    HuaBu.node_count = node_count
    HuaBu.edge_count = edge_count
    HuaBu.version = HuaBu.version + 1
    HuaBu.updated_at = DangQianShiJian
    if cover:
        HuaBu.cover_url = cover
        HuaBuXiangMu.cover_url = cover
    HuaBuXiangMu.canvas_count = db.execute(
        select(func.count())
        .select_from(Canvas)
        .where(Canvas.project_id == HuaBuXiangMu.id, Canvas.is_deleted == 0)
    ).scalar_one()
    HuaBuXiangMu.last_canvas_id = HuaBu.id
    HuaBuXiangMu.last_edited_at = DangQianShiJian
    HuaBuXiangMu.updated_at = DangQianShiJian
    if snapshot:
        _add_snapshot(db, HuaBu)
    db.commit()
    db.refresh(HuaBu)
    return HuaBu


def _add_snapshot(db: Session, HuaBu: Canvas, created_by: int | None = None) -> None:
    db.add(
        CanvasVersion(
            canvas_id=HuaBu.id,
            version=HuaBu.version,
            graph=HuaBu.graph,
            created_by=created_by,
            created_at=datetime.now(),
        )
    )
    db.flush()
    keep_ids = list(
        db.execute(
            select(CanvasVersion.id)
            .where(CanvasVersion.canvas_id == HuaBu.id)
            .order_by(CanvasVersion.id.desc())
            .limit(VERSION_KEEP)
        ).scalars()
    )
    if keep_ids:
        db.execute(
            CanvasVersion.__table__.delete().where(
                CanvasVersion.canvas_id == HuaBu.id, CanvasVersion.id.not_in(keep_ids)
            )
        )


def list_versions(db: Session, user: User, project_id: int, canvas_id: int) -> list[dict[str, Any]]:
    HuaBu = get_canvas(db, user, project_id, canvas_id)
    LieBiao = list(
        db.execute(
            select(CanvasVersion)
            .where(CanvasVersion.canvas_id == HuaBu.id)
            .order_by(CanvasVersion.version.desc())
            .limit(VERSION_KEEP)
        ).scalars()
    )
    return [
        {
            "id": v.id,
            "version": v.version,
            "node_count": len((v.graph or {}).get("nodes") or []),
            "edge_count": len((v.graph or {}).get("edges") or []),
            "created_at": _iso(v.created_at),
        }
        for v in LieBiao
    ]


def restore_version(db: Session, user: User, project_id: int, canvas_id: int, version_id: int) -> Canvas:
    HuaBuXiangMu = get_project(db, user, project_id)
    HuaBu = _lock_canvas(db, project_id, canvas_id)
    snap = db.execute(
        select(CanvasVersion).where(
            CanvasVersion.id == version_id, CanvasVersion.canvas_id == HuaBu.id
        )
    ).scalar_one_or_none()
    if snap is None:
        raise not_found("版本不存在")
    payload, node_count, edge_count, cover = _validate_graph(snap.graph or GRAPH_EMPTY)
    DangQianShiJian = datetime.now()
    HuaBu.graph = payload
    HuaBu.node_count = node_count
    HuaBu.edge_count = edge_count
    HuaBu.version = HuaBu.version + 1
    HuaBu.updated_at = DangQianShiJian
    if cover:
        HuaBu.cover_url = cover
        HuaBuXiangMu.cover_url = cover
    HuaBuXiangMu.last_edited_at = DangQianShiJian
    HuaBuXiangMu.last_canvas_id = HuaBu.id
    HuaBuXiangMu.updated_at = DangQianShiJian
    _add_snapshot(db, HuaBu, created_by=user.id)
    db.commit()
    db.refresh(HuaBu)
    return HuaBu


# ---------------------------------------------------------------- 编辑锁（单画布单编辑器）


def acquire_lock(db: Session, user: User, project_id: int, canvas_id: int, owner: str) -> Canvas:
    owner = (owner or "").strip()
    if not (1 <= len(owner) <= 64):
        raise param_error("owner 不能为空且不超过 64 字符")
    get_project(db, user, project_id)
    HuaBu = _lock_canvas(db, project_id, canvas_id)
    DangQianShiJian = datetime.now()
    # 编辑锁只防“同一画布两个编辑器同时写”；锁过期时间留得短，页面崩了也能自动释放。
    if (
        HuaBu.lock_owner
        and HuaBu.lock_owner != owner
        and HuaBu.lock_expires_at
        and HuaBu.lock_expires_at > DangQianShiJian
    ):
        raise AppError(
            PRECONDITION_FAILED,
            "此画布已在其他标签页或浏览器中打开，请刷新页面以继续编辑",
            http_status=409,
            data={"lock_owner": HuaBu.lock_owner, "lock_expires_at": _iso(HuaBu.lock_expires_at)},
        )
    HuaBu.lock_owner = owner
    HuaBu.lock_expires_at = DangQianShiJian + timedelta(seconds=LOCK_TTL_SECONDS)
    db.commit()
    db.refresh(HuaBu)
    return HuaBu


def release_lock(db: Session, user: User, project_id: int, canvas_id: int, owner: str) -> Canvas:
    get_project(db, user, project_id)
    HuaBu = _lock_canvas(db, project_id, canvas_id)
    if HuaBu.lock_owner and HuaBu.lock_owner != owner:
        raise AppError(
            PRECONDITION_FAILED,
            "编辑锁不属于当前会话",
            http_status=409,
            data={"lock_owner": HuaBu.lock_owner},
        )
    HuaBu.lock_owner = None
    HuaBu.lock_expires_at = None
    db.commit()
    db.refresh(HuaBu)
    return HuaBu


# ---------------------------------------------------------------- 节点类型 / 生成 / 历史


def list_node_types(db: Session) -> list[dict[str, Any]]:
    LieBiao = list(
        db.execute(
            select(CanvasNodeType)
            .where(CanvasNodeType.status == 1)
            .order_by(CanvasNodeType.sort_order, CanvasNodeType.id)
        ).scalars()
    )
    return [node_type_to_dict(t) for t in LieBiao]


GENERATE_KINDS = {
    "image": "image",
    "video": "video",
    "voice": "audio",
    "music": "audio",
    "text": "llm",
}


def generate(
    db: Session,
    user: User,
    *,
    canvas_id: int,
    node_id: str,
    kind: str,
    model_key: str,
    prompt: str,
    params: dict[str, Any] | None = None,
    reference_asset_ids: list[int] | None = None,
    first_frame_asset_id: int | None = None,
    last_frame_asset_id: int | None = None,
) -> tuple[Task, bool, str]:
    if kind not in GENERATE_KINDS:
        raise param_error("画布生成目前支持 image / video / voice / music / text")
    HuaBu = db.execute(
        select(Canvas).where(
            Canvas.id == canvas_id, Canvas.user_id == user.id, Canvas.is_deleted == 0
        )
    ).scalar_one_or_none()
    if HuaBu is None:
        raise not_found("画布不存在")
    node_id = (node_id or "").strip()
    if not (1 <= len(node_id) <= 64):
        raise param_error("node_id 不能为空且不超过 64 字符")

    HeBingTu: dict[str, Any] = dict(params or {})
    HeBingTu["prompt"] = prompt
    HeBingTu["canvas_id"] = HuaBu.id
    HeBingTu["node_id"] = node_id

    if kind in ("image", "video"):
        # 参考图必须是当前用户自己的图片；首帧单独算一张，不能和参考图列表重复，重复会被渠道拒。
        refs = studio.resolve_reference_assets(
            db, user, reference_asset_ids or [], expected_type="image"
        )
        first_frame = None
        if first_frame_asset_id is not None:
            if first_frame_asset_id in (reference_asset_ids or []):
                raise param_error("首帧图不要同时出现在参考图列表里")
            first_frame = studio.resolve_reference_assets(
                db, user, [first_frame_asset_id], expected_type="image"
            )[0]
        last_frame = None
        if last_frame_asset_id is not None and kind == "video":
            if last_frame_asset_id in (reference_asset_ids or []):
                raise param_error("尾帧图不要同时出现在参考图列表里")
            if first_frame_asset_id == last_frame_asset_id:
                raise param_error("首帧和尾帧不能是同一张图")
            last_frame = studio.resolve_reference_assets(
                db, user, [last_frame_asset_id], expected_type="image"
            )[0]
        HeBingTu["reference_image_count"] = len(refs) + (1 if first_frame else 0)
        if refs:
            HeBingTu["reference_assets"] = refs
        if first_frame:
            HeBingTu["first_frame"] = first_frame
        if last_frame:
            HeBingTu["last_frame"] = last_frame
    elif kind == "voice":
        HeBingTu["output_type"] = "audio"
        HeBingTu.setdefault("prompt_chars", len(prompt))
        if not HeBingTu.get("voice_id"):
            HeBingTu["voice_id"] = "mock-voice"
    elif kind == "music":
        HeBingTu["output_type"] = "audio"
    else:  # text / llm
        HeBingTu["output_type"] = "text"
        HeBingTu.setdefault("max_tokens", 800)

    # 画布内生成也走统一任务和积分预扣；前端只需要拿 task_no 轮询，不直接碰模型网关。
    task, created = tasks.create_task(
        db,
        user=user,
        biz_type=GENERATE_KINDS[kind],
        model_key=model_key,
        params=HeBingTu,
        project_type="canvas",
        project_id=HuaBu.id,
    )
    return task, created, node_id


def history(
    db: Session,
    user: User,
    *,
    canvas_id: int,
    biz_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    HuaBu = db.execute(
        select(Canvas).where(
            Canvas.id == canvas_id, Canvas.user_id == user.id, Canvas.is_deleted == 0
        )
    ).scalar_one_or_none()
    if HuaBu is None:
        raise not_found("画布不存在")
    YuJu = select(Task).where(
        Task.user_id == user.id,
        Task.project_type == "canvas",
        Task.project_id == HuaBu.id,
        Task.deleted_at.is_(None),
    )
    if biz_type:
        YuJu = YuJu.where(Task.biz_type == biz_type)
    LieBiao = list(
        db.execute(
            YuJu.order_by(Task.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).scalars()
    )
    items = []
    for t in LieBiao:
        item = tasks.task_to_dict(t)
        item["node_id"] = (t.params or {}).get("node_id")
        item["prompt"] = (t.params or {}).get("prompt")
        items.append(item)
    return {"items": items, "page": page, "page_size": page_size}


def list_assets(
    db: Session,
    user: User,
    *,
    asset_type: str | None = None,
    keyword: str | None = None,
    folder_id: int | None = None,
    unfiled: bool = False,
    tag: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    YuJu = select(Asset).where(Asset.user_id == user.id, Asset.is_deleted == 0)
    if asset_type:
        YuJu = YuJu.where(Asset.asset_type == asset_type)
    if keyword:
        YuJu = YuJu.where(Asset.name.like(f"%{keyword.strip()}%"))
    if unfiled:
        YuJu = YuJu.where(Asset.folder_id.is_(None))
    elif folder_id is not None:
        YuJu = YuJu.where(Asset.folder_id == folder_id)
    if tag:
        tag_row = db.execute(
            select(AssetTag).where(AssetTag.user_id == user.id, AssetTag.name == tag)
        ).scalar_one_or_none()
        if tag_row is None:
            return {"items": [], "page": page, "page_size": page_size}
        asset_ids = list(
            db.execute(
                select(AssetTagRelation.asset_id).where(AssetTagRelation.tag_id == tag_row.id)
            ).scalars()
        )
        YuJu = YuJu.where(Asset.id.in_(asset_ids or [-1]))
    LieBiao = list(
        db.execute(
            YuJu.order_by(Asset.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).scalars()
    )
    return {
        "items": [
            {
                "id": a.id,
                "asset_type": a.asset_type,
                "source": a.source,
                "name": a.name,
                "url": a.url,
                "thumbnail_url": a.thumbnail_url,
                "width": a.width,
                "height": a.height,
                "duration_ms": a.duration_ms,
                "folder_id": a.folder_id,
                "tags": a.tags or [],
                "created_at": _iso(a.created_at),
            }
            for a in LieBiao
        ],
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------- 资产库：文件夹 / 标签 / 归档


def folder_to_dict(f: AssetFolder) -> dict[str, Any]:
    return {
        "id": f.id,
        "parent_id": f.parent_id,
        "name": f.name,
        "level": f.level,
        "path": f.path,
    }


def list_folders(db: Session, user: User) -> list[dict[str, Any]]:
    LieBiao = db.execute(
        select(AssetFolder)
        .where(AssetFolder.user_id == user.id)
        .order_by(AssetFolder.level, AssetFolder.id)
    ).scalars()
    return [folder_to_dict(f) for f in LieBiao]


def create_folder(
    db: Session, user: User, *, name: str, parent_id: int | None = None
) -> AssetFolder:
    name = (name or "").strip()
    if not (1 <= len(name) <= 64):
        raise param_error("文件夹名称需为 1–64 字")
    level = 1
    path = "/" + name
    if parent_id is not None:
        parent = db.execute(
            select(AssetFolder).where(
                AssetFolder.id == parent_id, AssetFolder.user_id == user.id
            )
        ).scalar_one_or_none()
        if parent is None:
            raise not_found("父文件夹不存在")
        level = parent.level + 1
        if level > 3:
            raise param_error("资产文件夹最多 3 级")
        path = parent.path.rstrip("/") + "/" + name
    WenJianJia = AssetFolder(
        space_id=0,
        user_id=user.id,
        parent_id=parent_id,
        name=name,
        level=level,
        path=path,
        created_at=datetime.now(),
    )
    db.add(WenJianJia)
    db.commit()
    db.refresh(WenJianJia)
    return WenJianJia


def delete_folder(db: Session, user: User, folder_id: int) -> None:
    WenJianJia = db.execute(
        select(AssetFolder).where(
            AssetFolder.id == folder_id, AssetFolder.user_id == user.id
        )
    ).scalar_one_or_none()
    if WenJianJia is None:
        raise not_found("文件夹不存在")
    has_child = db.execute(
        select(func.count()).select_from(AssetFolder).where(AssetFolder.parent_id == WenJianJia.id)
    ).scalar_one()
    if has_child:
        raise param_error("请先删除子文件夹")
    for ZiChan in db.execute(
        select(Asset).where(Asset.user_id == user.id, Asset.folder_id == WenJianJia.id)
    ).scalars():
        ZiChan.folder_id = None
    db.delete(WenJianJia)
    db.commit()


def list_tags(db: Session, user: User) -> list[dict[str, Any]]:
    LieBiao = db.execute(
        select(AssetTag).where(AssetTag.user_id == user.id).order_by(AssetTag.id)
    ).scalars()
    return [{"id": t.id, "name": t.name} for t in LieBiao]


def create_tag(db: Session, user: User, name: str) -> dict[str, Any]:
    name = (name or "").strip()
    if not (1 <= len(name) <= 32):
        raise param_error("标签名称需为 1–32 字")
    tag = db.execute(
        select(AssetTag).where(AssetTag.user_id == user.id, AssetTag.name == name)
    ).scalar_one_or_none()
    if tag is None:
        tag = AssetTag(space_id=0, user_id=user.id, name=name)
        db.add(tag)
        db.commit()
        db.refresh(tag)
    return {"id": tag.id, "name": tag.name}


def delete_tag(db: Session, user: User, tag_id: int) -> None:
    tag = db.execute(
        select(AssetTag).where(AssetTag.id == tag_id, AssetTag.user_id == user.id)
    ).scalar_one_or_none()
    if tag is None:
        raise not_found("标签不存在")
    db.query(AssetTagRelation).filter(AssetTagRelation.tag_id == tag.id).delete()
    db.delete(tag)
    db.commit()


def _ensure_tags(db: Session, user: User, names: list[str]) -> list[AssetTag]:
    clean: list[str] = []
    for raw in names:
        name = str(raw or "").strip()[:32]
        if name and name not in clean:
            clean.append(name)
    if len(clean) > 5:
        raise param_error("单个素材最多 5 个标签")
    tags: list[AssetTag] = []
    for name in clean:
        tag = db.execute(
            select(AssetTag).where(AssetTag.user_id == user.id, AssetTag.name == name)
        ).scalar_one_or_none()
        if tag is None:
            tag = AssetTag(space_id=0, user_id=user.id, name=name)
            db.add(tag)
            db.flush()
        tags.append(tag)
    return tags


def _set_tags(db: Session, user: User, ZiChan: Asset, names: list[str]) -> None:
    tags = _ensure_tags(db, user, names)
    db.query(AssetTagRelation).filter(AssetTagRelation.asset_id == ZiChan.id).delete()
    for tag in tags:
        db.add(AssetTagRelation(asset_id=ZiChan.id, tag_id=tag.id))
    ZiChan.tags = [t.name for t in tags]
    ZiChan.updated_at = datetime.now()


def update_asset(
    db: Session,
    user: User,
    asset_id: int,
    *,
    name: str | None = None,
    folder_id: int | None = None,
    folder_set: bool = False,
    tags: list[str] | None = None,
) -> Asset:
    ZiChan = db.execute(
        select(Asset).where(
            Asset.id == asset_id, Asset.user_id == user.id, Asset.is_deleted == 0
        )
    ).scalar_one_or_none()
    if ZiChan is None:
        raise not_found("素材不存在")
    if name is not None:
        ZiChan.name = (name or "").strip()[:128]
    if folder_set:
        if folder_id is not None:
            WenJianJia = db.execute(
                select(AssetFolder).where(
                    AssetFolder.id == folder_id, AssetFolder.user_id == user.id
                )
            ).scalar_one_or_none()
            if WenJianJia is None:
                raise not_found("文件夹不存在")
        ZiChan.folder_id = folder_id
    if tags is not None:
        _set_tags(db, user, ZiChan, tags)
    ZiChan.updated_at = datetime.now()
    db.commit()
    db.refresh(ZiChan)
    return ZiChan


def batch_save(
    db: Session,
    user: User,
    *,
    asset_ids: list[int],
    folder_id: int | None = None,
    tags: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not asset_ids:
        raise param_error("请选择要归档的素材")
    saved = []
    for asset_id in asset_ids[:100]:
        ZiChan = update_asset(
            db,
            user,
            asset_id,
            folder_id=folder_id,
            folder_set=True,
            tags=tags or [],
        )
        saved.append(
            {
                "id": ZiChan.id,
                "name": ZiChan.name,
                "folder_id": ZiChan.folder_id,
                "tags": ZiChan.tags or [],
            }
        )
    return saved
