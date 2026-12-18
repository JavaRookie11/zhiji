"""我的画布：项目 / 画布图 / 版本 / 编辑锁 / 画布内生成。

图数据整图存 `canvases.graph`（JSON：`{nodes, edges, viewport}`），用 `version` 做乐观锁。
节点类型由 `canvas_node_types` 表下发，前端按 schema 渲染，加节点不改前端。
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
    stmt = select(CanvasProject).where(*conditions)
    sort_col = CanvasProject.created_at if sort == "created_at" else CanvasProject.last_edited_at
    stmt = stmt.order_by(sort_col.asc() if order == "asc" else sort_col.desc())
    rows = list(db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars())
    total = db.execute(
        select(func.count()).select_from(CanvasProject).where(*conditions)
    ).scalar_one()
    return {
        "items": [project_to_dict(p) for p in rows],
        "page": page,
        "page_size": page_size,
        "total": int(total),
    }


def get_project(db: Session, user: User, project_id: int) -> CanvasProject:
    project = db.execute(
        select(CanvasProject).where(
            CanvasProject.id == project_id,
            CanvasProject.user_id == user.id,
            CanvasProject.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if project is None:
        raise AppError(PROJECT_NOT_FOUND, "画布项目不存在", http_status=404)
    return project


def create_project(db: Session, user: User, *, name: str, description: str = "") -> tuple[CanvasProject, Canvas]:
    name = (name or "").strip()
    if not (1 <= len(name) <= 40):
        raise param_error("项目名称需为 1–40 字")
    if len(description or "") > 200:
        raise param_error("项目描述不能超过 200 字")
    now = datetime.now()
    project = CanvasProject(
        space_id=0,
        user_id=user.id,
        name=name,
        description=description or "",
        canvas_count=1,
        last_edited_at=now,
        is_deleted=0,
        created_at=now,
        updated_at=now,
    )
    db.add(project)
    db.flush()
    canvas = Canvas(
        project_id=project.id,
        space_id=0,
        user_id=user.id,
        name="画布 1",
        sort_order=0,
        version=1,
        graph=json.loads(json.dumps(GRAPH_EMPTY)),
        node_count=0,
        edge_count=0,
        is_deleted=0,
        created_at=now,
        updated_at=now,
    )
    db.add(canvas)
    db.flush()
    project.last_canvas_id = canvas.id
    db.commit()
    db.refresh(project)
    db.refresh(canvas)
    return project, canvas


def patch_project(
    db: Session,
    user: User,
    project_id: int,
    *,
    name: str | None = None,
    description: str | None = None,
    cover_url: str | None = None,
) -> CanvasProject:
    project = get_project(db, user, project_id)
    if name is not None:
        name = name.strip()
        if not (1 <= len(name) <= 40):
            raise param_error("项目名称需为 1–40 字")
        project.name = name
    if description is not None:
        if len(description) > 200:
            raise param_error("项目描述不能超过 200 字")
        project.description = description
    if cover_url is not None:
        project.cover_url = cover_url or None
    project.updated_at = datetime.now()
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, user: User, project_id: int) -> None:
    project = get_project(db, user, project_id)
    now = datetime.now()
    project.is_deleted = 1
    project.updated_at = now
    for canvas in db.execute(
        select(Canvas).where(Canvas.project_id == project.id, Canvas.is_deleted == 0)
    ).scalars():
        canvas.is_deleted = 1
        canvas.updated_at = now
    db.commit()


# ---------------------------------------------------------------- 画布


def list_canvases(db: Session, user: User, project_id: int) -> list[dict[str, Any]]:
    project = get_project(db, user, project_id)
    rows = list(
        db.execute(
            select(Canvas)
            .where(Canvas.project_id == project.id, Canvas.is_deleted == 0)
            .order_by(Canvas.sort_order, Canvas.id)
        ).scalars()
    )
    return [canvas_to_dict(c) for c in rows]


def create_canvas(db: Session, user: User, project_id: int, *, name: str | None = None) -> Canvas:
    project = get_project(db, user, project_id)
    now = datetime.now()
    count = db.execute(
        select(func.count())
        .select_from(Canvas)
        .where(Canvas.project_id == project.id, Canvas.is_deleted == 0)
    ).scalar_one()
    canvas = Canvas(
        project_id=project.id,
        space_id=0,
        user_id=user.id,
        name=(name or f"画布 {int(count) + 1}").strip()[:64] or f"画布 {int(count) + 1}",
        sort_order=int(count),
        version=1,
        graph=json.loads(json.dumps(GRAPH_EMPTY)),
        node_count=0,
        edge_count=0,
        is_deleted=0,
        created_at=now,
        updated_at=now,
    )
    db.add(canvas)
    db.flush()
    project.canvas_count = int(count) + 1
    project.last_canvas_id = canvas.id
    project.last_edited_at = now
    project.updated_at = now
    db.commit()
    db.refresh(canvas)
    return canvas


def get_canvas(db: Session, user: User, project_id: int, canvas_id: int) -> Canvas:
    project = get_project(db, user, project_id)
    canvas = db.execute(
        select(Canvas).where(
            Canvas.id == canvas_id, Canvas.project_id == project.id, Canvas.is_deleted == 0
        )
    ).scalar_one_or_none()
    if canvas is None:
        raise not_found("画布不存在")
    return canvas


def _validate_graph(graph: Any) -> tuple[dict[str, Any], int, int, str | None]:
    if not isinstance(graph, dict):
        raise param_error("graph 必须是对象")
    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise param_error("graph.nodes / graph.edges 必须是数组")
    if len(nodes) > MAX_NODES:
        raise param_error(f"单画布节点不能超过 {MAX_NODES} 个")
    if len(edges) > MAX_EDGES:
        raise param_error(f"单画布连线不能超过 {MAX_EDGES} 条")
    node_ids = {str(n.get("id")) for n in nodes if isinstance(n, dict) and n.get("id") is not None}
    for e in edges:
        if not isinstance(e, dict):
            raise param_error("连线格式不正确")
        if str(e.get("source")) not in node_ids or str(e.get("target")) not in node_ids:
            raise param_error("连线必须指向画布内已存在的节点")
        if str(e.get("source")) == str(e.get("target")):
            raise param_error("不允许节点自环")
    payload = {**graph, "viewport": graph.get("viewport") or {"x": 0, "y": 0, "zoom": 1}}
    if len(json.dumps(payload, ensure_ascii=False)) > MAX_GRAPH_BYTES:
        raise param_error("画布数据过大")
    cover = _first_image_url(nodes)
    return payload, len(nodes), len(edges), cover


def _first_image_url(nodes: list[Any]) -> str | None:
    for n in nodes:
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
    project = get_project(db, user, project_id)
    canvas = get_canvas(db, user, project_id, canvas_id)
    if int(version) != canvas.version:
        raise AppError(
            PRECONDITION_FAILED,
            "画布已在别处更新，请刷新后重试",
            http_status=409,
            data={"version": canvas.version},
        )
    payload, node_count, edge_count, cover = _validate_graph(graph)
    now = datetime.now()
    canvas.graph = payload
    canvas.node_count = node_count
    canvas.edge_count = edge_count
    canvas.version = canvas.version + 1
    canvas.updated_at = now
    if cover:
        canvas.cover_url = cover
        project.cover_url = cover
    project.canvas_count = db.execute(
        select(func.count())
        .select_from(Canvas)
        .where(Canvas.project_id == project.id, Canvas.is_deleted == 0)
    ).scalar_one()
    project.last_canvas_id = canvas.id
    project.last_edited_at = now
    project.updated_at = now
    if snapshot:
        _add_snapshot(db, canvas)
    db.commit()
    db.refresh(canvas)
    return canvas


def _add_snapshot(db: Session, canvas: Canvas, created_by: int | None = None) -> None:
    db.add(
        CanvasVersion(
            canvas_id=canvas.id,
            version=canvas.version,
            graph=canvas.graph,
            created_by=created_by,
            created_at=datetime.now(),
        )
    )
    db.flush()
    keep_ids = list(
        db.execute(
            select(CanvasVersion.id)
            .where(CanvasVersion.canvas_id == canvas.id)
            .order_by(CanvasVersion.id.desc())
            .limit(VERSION_KEEP)
        ).scalars()
    )
    if keep_ids:
        db.execute(
            CanvasVersion.__table__.delete().where(
                CanvasVersion.canvas_id == canvas.id, CanvasVersion.id.not_in(keep_ids)
            )
        )


def list_versions(db: Session, user: User, project_id: int, canvas_id: int) -> list[dict[str, Any]]:
    canvas = get_canvas(db, user, project_id, canvas_id)
    rows = list(
        db.execute(
            select(CanvasVersion)
            .where(CanvasVersion.canvas_id == canvas.id)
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
        for v in rows
    ]


def restore_version(db: Session, user: User, project_id: int, canvas_id: int, version_id: int) -> Canvas:
    project = get_project(db, user, project_id)
    canvas = get_canvas(db, user, project_id, canvas_id)
    snap = db.execute(
        select(CanvasVersion).where(
            CanvasVersion.id == version_id, CanvasVersion.canvas_id == canvas.id
        )
    ).scalar_one_or_none()
    if snap is None:
        raise not_found("版本不存在")
    payload, node_count, edge_count, cover = _validate_graph(snap.graph or GRAPH_EMPTY)
    now = datetime.now()
    canvas.graph = payload
    canvas.node_count = node_count
    canvas.edge_count = edge_count
    canvas.version = canvas.version + 1
    canvas.updated_at = now
    if cover:
        canvas.cover_url = cover
        project.cover_url = cover
    project.last_edited_at = now
    project.last_canvas_id = canvas.id
    project.updated_at = now
    _add_snapshot(db, canvas, created_by=user.id)
    db.commit()
    db.refresh(canvas)
    return canvas


# ---------------------------------------------------------------- 编辑锁（单画布单编辑器）


def acquire_lock(db: Session, user: User, project_id: int, canvas_id: int, owner: str) -> Canvas:
    owner = (owner or "").strip()
    if not (1 <= len(owner) <= 64):
        raise param_error("owner 不能为空且不超过 64 字符")
    canvas = get_canvas(db, user, project_id, canvas_id)
    now = datetime.now()
    if (
        canvas.lock_owner
        and canvas.lock_owner != owner
        and canvas.lock_expires_at
        and canvas.lock_expires_at > now
    ):
        raise AppError(
            PRECONDITION_FAILED,
            "此画布已在其他标签页或浏览器中打开，请刷新页面以继续编辑",
            http_status=409,
            data={"lock_owner": canvas.lock_owner, "lock_expires_at": _iso(canvas.lock_expires_at)},
        )
    canvas.lock_owner = owner
    canvas.lock_expires_at = now + timedelta(seconds=LOCK_TTL_SECONDS)
    db.commit()
    db.refresh(canvas)
    return canvas


def release_lock(db: Session, user: User, project_id: int, canvas_id: int, owner: str) -> Canvas:
    canvas = get_canvas(db, user, project_id, canvas_id)
    if canvas.lock_owner and canvas.lock_owner != owner:
        raise AppError(
            PRECONDITION_FAILED,
            "编辑锁不属于当前会话",
            http_status=409,
            data={"lock_owner": canvas.lock_owner},
        )
    canvas.lock_owner = None
    canvas.lock_expires_at = None
    db.commit()
    db.refresh(canvas)
    return canvas


# ---------------------------------------------------------------- 节点类型 / 生成 / 历史


def list_node_types(db: Session) -> list[dict[str, Any]]:
    rows = list(
        db.execute(
            select(CanvasNodeType)
            .where(CanvasNodeType.status == 1)
            .order_by(CanvasNodeType.sort_order, CanvasNodeType.id)
        ).scalars()
    )
    return [node_type_to_dict(t) for t in rows]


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
) -> tuple[Task, bool, str]:
    if kind not in GENERATE_KINDS:
        raise param_error("画布生成目前支持 image / video / voice / music / text")
    canvas = db.execute(
        select(Canvas).where(
            Canvas.id == canvas_id, Canvas.user_id == user.id, Canvas.is_deleted == 0
        )
    ).scalar_one_or_none()
    if canvas is None:
        raise not_found("画布不存在")
    node_id = (node_id or "").strip()
    if not (1 <= len(node_id) <= 64):
        raise param_error("node_id 不能为空且不超过 64 字符")

    merged: dict[str, Any] = dict(params or {})
    merged["prompt"] = prompt
    merged["canvas_id"] = canvas.id
    merged["node_id"] = node_id

    if kind in ("image", "video"):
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
        merged["reference_image_count"] = len(refs) + (1 if first_frame else 0)
        if refs:
            merged["reference_assets"] = refs
        if first_frame:
            merged["first_frame"] = first_frame
    elif kind == "voice":
        merged["output_type"] = "audio"
        merged.setdefault("prompt_chars", len(prompt))
        if not merged.get("voice_id"):
            merged["voice_id"] = "mock-voice"
    elif kind == "music":
        merged["output_type"] = "audio"
    else:  # text / llm
        merged["output_type"] = "text"
        merged.setdefault("max_tokens", 800)

    task, created = tasks.create_task(
        db,
        user=user,
        biz_type=GENERATE_KINDS[kind],
        model_key=model_key,
        params=merged,
        project_type="canvas",
        project_id=canvas.id,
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
    canvas = db.execute(
        select(Canvas).where(
            Canvas.id == canvas_id, Canvas.user_id == user.id, Canvas.is_deleted == 0
        )
    ).scalar_one_or_none()
    if canvas is None:
        raise not_found("画布不存在")
    stmt = select(Task).where(
        Task.user_id == user.id,
        Task.project_type == "canvas",
        Task.project_id == canvas.id,
        Task.deleted_at.is_(None),
    )
    if biz_type:
        stmt = stmt.where(Task.biz_type == biz_type)
    rows = list(
        db.execute(
            stmt.order_by(Task.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).scalars()
    )
    items = []
    for t in rows:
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
    stmt = select(Asset).where(Asset.user_id == user.id, Asset.is_deleted == 0)
    if asset_type:
        stmt = stmt.where(Asset.asset_type == asset_type)
    if keyword:
        stmt = stmt.where(Asset.name.like(f"%{keyword.strip()}%"))
    if unfiled:
        stmt = stmt.where(Asset.folder_id.is_(None))
    elif folder_id is not None:
        stmt = stmt.where(Asset.folder_id == folder_id)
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
        stmt = stmt.where(Asset.id.in_(asset_ids or [-1]))
    rows = list(
        db.execute(
            stmt.order_by(Asset.id.desc()).offset((page - 1) * page_size).limit(page_size)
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
            for a in rows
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
    rows = db.execute(
        select(AssetFolder)
        .where(AssetFolder.user_id == user.id)
        .order_by(AssetFolder.level, AssetFolder.id)
    ).scalars()
    return [folder_to_dict(f) for f in rows]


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
    folder = AssetFolder(
        space_id=0,
        user_id=user.id,
        parent_id=parent_id,
        name=name,
        level=level,
        path=path,
        created_at=datetime.now(),
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


def delete_folder(db: Session, user: User, folder_id: int) -> None:
    folder = db.execute(
        select(AssetFolder).where(
            AssetFolder.id == folder_id, AssetFolder.user_id == user.id
        )
    ).scalar_one_or_none()
    if folder is None:
        raise not_found("文件夹不存在")
    has_child = db.execute(
        select(func.count()).select_from(AssetFolder).where(AssetFolder.parent_id == folder.id)
    ).scalar_one()
    if has_child:
        raise param_error("请先删除子文件夹")
    for asset in db.execute(
        select(Asset).where(Asset.user_id == user.id, Asset.folder_id == folder.id)
    ).scalars():
        asset.folder_id = None
    db.delete(folder)
    db.commit()


def list_tags(db: Session, user: User) -> list[dict[str, Any]]:
    rows = db.execute(
        select(AssetTag).where(AssetTag.user_id == user.id).order_by(AssetTag.id)
    ).scalars()
    return [{"id": t.id, "name": t.name} for t in rows]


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


def _set_tags(db: Session, user: User, asset: Asset, names: list[str]) -> None:
    tags = _ensure_tags(db, user, names)
    db.query(AssetTagRelation).filter(AssetTagRelation.asset_id == asset.id).delete()
    for tag in tags:
        db.add(AssetTagRelation(asset_id=asset.id, tag_id=tag.id))
    asset.tags = [t.name for t in tags]
    asset.updated_at = datetime.now()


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
    asset = db.execute(
        select(Asset).where(
            Asset.id == asset_id, Asset.user_id == user.id, Asset.is_deleted == 0
        )
    ).scalar_one_or_none()
    if asset is None:
        raise not_found("素材不存在")
    if name is not None:
        asset.name = (name or "").strip()[:128]
    if folder_set:
        if folder_id is not None:
            folder = db.execute(
                select(AssetFolder).where(
                    AssetFolder.id == folder_id, AssetFolder.user_id == user.id
                )
            ).scalar_one_or_none()
            if folder is None:
                raise not_found("文件夹不存在")
        asset.folder_id = folder_id
    if tags is not None:
        _set_tags(db, user, asset, tags)
    asset.updated_at = datetime.now()
    db.commit()
    db.refresh(asset)
    return asset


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
        asset = update_asset(
            db,
            user,
            asset_id,
            folder_id=folder_id,
            folder_set=True,
            tags=tags or [],
        )
        saved.append(
            {
                "id": asset.id,
                "name": asset.name,
                "folder_id": asset.folder_id,
                "tags": asset.tags or [],
            }
        )
    return saved
