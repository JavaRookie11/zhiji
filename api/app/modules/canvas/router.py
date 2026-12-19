from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Query, UploadFile
from pydantic import BaseModel, Field

from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.modules.canvas import imaging, media, service
from app.modules.studio import service as studio

router = APIRouter(tags=["canvas"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=255)


class ProjectPatchIn(BaseModel):
    name: str | None = None
    description: str | None = None
    cover_url: str | None = None


class CanvasIn(BaseModel):
    name: str | None = None


class CanvasSaveIn(BaseModel):
    graph: dict[str, Any]
    version: int = Field(ge=1)
    snapshot: bool = False


class LockIn(BaseModel):
    owner: str = Field(min_length=1, max_length=64)


class GenerateIn(BaseModel):
    canvas_id: int
    node_id: str = Field(min_length=1, max_length=64)
    model_key: str
    prompt: str = Field(min_length=1, max_length=100000)
    params: dict[str, Any] = Field(default_factory=dict)
    reference_asset_ids: list[int] = Field(default_factory=list, max_length=16)
    first_frame_asset_id: int | None = None
    last_frame_asset_id: int | None = None


class ImageProcessIn(BaseModel):
    asset_id: int
    operation: str = Field(min_length=1, max_length=32)
    params: dict[str, Any] = Field(default_factory=dict)


class MediaProcessIn(BaseModel):
    asset_id: int
    params: dict[str, Any] = Field(default_factory=dict)


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    parent_id: int | None = None


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=32)


class AssetPatchIn(BaseModel):
    name: str | None = None
    folder_id: int | None = None
    tags: list[str] | None = None


class BatchSaveIn(BaseModel):
    asset_ids: list[int] = Field(default_factory=list, max_length=100)
    folder_id: int | None = None
    tags: list[str] = Field(default_factory=list, max_length=5)


# ------------------------------------------------------------ 节点类型


@router.get("/canvas-studio/node-types")
def node_types(db: DbSession):
    return ok(service.list_node_types(db))


# ------------------------------------------------------------ 项目


@router.get("/canvas-studio/projects")
def projects(
    db: DbSession,
    user: CurrentUser,
    keyword: str | None = None,
    sort: str = Query(default="last_edited", pattern="^(last_edited|created_at)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return ok(
        service.list_projects(
            db, user, keyword=keyword, sort=sort, order=order, page=page, page_size=page_size
        )
    )


@router.post("/canvas-studio/projects")
def project_create(body: ProjectIn, db: DbSession, user: CurrentUser):
    project, canvas = service.create_project(
        db, user, name=body.name, description=body.description
    )
    return ok(
        {
            "project": service.project_to_dict(project),
            "canvas": service.canvas_to_dict(canvas, with_graph=True),
        }
    )


@router.get("/canvas-studio/projects/{project_id}")
def project_get(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.project_to_dict(service.get_project(db, user, project_id)))


@router.patch("/canvas-studio/projects/{project_id}")
def project_patch(project_id: int, body: ProjectPatchIn, db: DbSession, user: CurrentUser):
    project = service.patch_project(
        db,
        user,
        project_id,
        name=body.name,
        description=body.description,
        cover_url=body.cover_url,
    )
    return ok(service.project_to_dict(project))


@router.delete("/canvas-studio/projects/{project_id}")
def project_delete(project_id: int, db: DbSession, user: CurrentUser):
    service.delete_project(db, user, project_id)
    return ok()


@router.get("/canvas-studio/projects/{project_id}/canvases")
def canvases(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.list_canvases(db, user, project_id))


@router.post("/canvas-studio/projects/{project_id}/canvases")
def canvas_create(project_id: int, body: CanvasIn, db: DbSession, user: CurrentUser):
    canvas = service.create_canvas(db, user, project_id, name=body.name)
    return ok(service.canvas_to_dict(canvas, with_graph=True))


# ------------------------------------------------------------ 画布图 / 版本 / 锁


@router.get("/canvas-studio/projects/{project_id}/canvases/{canvas_id}")
def canvas_get(project_id: int, canvas_id: int, db: DbSession, user: CurrentUser):
    canvas = service.get_canvas(db, user, project_id, canvas_id)
    return ok(service.canvas_to_dict(canvas, with_graph=True))


@router.put("/canvas-studio/projects/{project_id}/canvases/{canvas_id}")
def canvas_save(
    project_id: int, canvas_id: int, body: CanvasSaveIn, db: DbSession, user: CurrentUser
):
    canvas = service.save_canvas(
        db,
        user,
        project_id,
        canvas_id,
        graph=body.graph,
        version=body.version,
        snapshot=body.snapshot,
    )
    return ok(service.canvas_to_dict(canvas, with_graph=False))


@router.get("/canvas-studio/projects/{project_id}/canvases/{canvas_id}/versions")
def canvas_versions(project_id: int, canvas_id: int, db: DbSession, user: CurrentUser):
    return ok(service.list_versions(db, user, project_id, canvas_id))


@router.post(
    "/canvas-studio/projects/{project_id}/canvases/{canvas_id}/versions/{version_id}/restore"
)
def canvas_restore(
    project_id: int, canvas_id: int, version_id: int, db: DbSession, user: CurrentUser
):
    canvas = service.restore_version(db, user, project_id, canvas_id, version_id)
    return ok(service.canvas_to_dict(canvas, with_graph=False))


@router.post("/canvas-studio/projects/{project_id}/canvases/{canvas_id}/lock")
def canvas_lock(project_id: int, canvas_id: int, body: LockIn, db: DbSession, user: CurrentUser):
    canvas = service.acquire_lock(db, user, project_id, canvas_id, body.owner)
    return ok(service.canvas_to_dict(canvas))


@router.delete("/canvas-studio/projects/{project_id}/canvases/{canvas_id}/lock")
def canvas_unlock(
    project_id: int, canvas_id: int, db: DbSession, user: CurrentUser, owner: str = Query(...)
):
    canvas = service.release_lock(db, user, project_id, canvas_id, owner)
    return ok(service.canvas_to_dict(canvas))


# ------------------------------------------------------------ 画布内生成 / 历史 / 素材


@router.post("/canvas-studio/generate/{kind}")
def canvas_generate(kind: str, body: GenerateIn, db: DbSession, user: CurrentUser):
    task, created, node_id = service.generate(
        db,
        user,
        canvas_id=body.canvas_id,
        node_id=body.node_id,
        kind=kind,
        model_key=body.model_key,
        prompt=body.prompt,
        params=body.params,
        reference_asset_ids=body.reference_asset_ids,
        first_frame_asset_id=body.first_frame_asset_id,
        last_frame_asset_id=body.last_frame_asset_id,
    )
    return ok(
        {
            "task_no": task.task_no,
            "status": task.status,
            "estimated_points": task.estimated_points,
            "created": created,
            "node_id": node_id,
            "canvas_id": body.canvas_id,
        }
    )


@router.post("/canvas-studio/image/process")
def image_process(body: ImageProcessIn, db: DbSession, user: CurrentUser):
    return ok(
        imaging.process(
            db, user, asset_id=body.asset_id, operation=body.operation, params=body.params
        )
    )


@router.post("/canvas-studio/video/{operation}")
def video_process(operation: str, body: MediaProcessIn, db: DbSession, user: CurrentUser):
    return ok(
        media.process(
            db, user, asset_id=body.asset_id, operation=operation, params=body.params
        )
    )


@router.get("/canvas-studio/history")
def canvas_history(
    db: DbSession,
    user: CurrentUser,
    canvas_id: int = Query(...),
    type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return ok(
        service.history(
            db, user, canvas_id=canvas_id, biz_type=type, page=page, page_size=page_size
        )
    )


@router.get("/canvas-studio/assets")
def canvas_assets(
    db: DbSession,
    user: CurrentUser,
    asset_type: str | None = None,
    keyword: str | None = None,
    folder_id: int | None = None,
    unfiled: bool = False,
    tag: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return ok(
        service.list_assets(
            db,
            user,
            asset_type=asset_type,
            keyword=keyword,
            folder_id=folder_id,
            unfiled=unfiled,
            tag=tag,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/canvas-studio/folders")
def folders(db: DbSession, user: CurrentUser):
    return ok(service.list_folders(db, user))


@router.post("/canvas-studio/folders")
def folder_create(body: FolderIn, db: DbSession, user: CurrentUser):
    return ok(service.folder_to_dict(service.create_folder(db, user, name=body.name, parent_id=body.parent_id)))


@router.delete("/canvas-studio/folders/{folder_id}")
def folder_delete(folder_id: int, db: DbSession, user: CurrentUser):
    service.delete_folder(db, user, folder_id)
    return ok()


@router.get("/canvas-studio/tags")
def tags(db: DbSession, user: CurrentUser):
    return ok(service.list_tags(db, user))


@router.post("/canvas-studio/tags")
def tag_create(body: TagIn, db: DbSession, user: CurrentUser):
    return ok(service.create_tag(db, user, body.name))


@router.delete("/canvas-studio/tags/{tag_id}")
def tag_delete(tag_id: int, db: DbSession, user: CurrentUser):
    service.delete_tag(db, user, tag_id)
    return ok()


@router.patch("/canvas-studio/assets/{asset_id}")
def asset_patch(asset_id: int, body: AssetPatchIn, db: DbSession, user: CurrentUser):
    fields = body.model_dump(exclude_unset=True)
    asset = service.update_asset(
        db,
        user,
        asset_id,
        name=fields.get("name"),
        folder_id=fields.get("folder_id"),
        folder_set="folder_id" in fields,
        tags=fields.get("tags"),
    )
    return ok(
        {
            "id": asset.id,
            "name": asset.name,
            "folder_id": asset.folder_id,
            "tags": asset.tags or [],
        }
    )


@router.post("/canvas-studio/assets/batch-save")
def assets_batch_save(body: BatchSaveIn, db: DbSession, user: CurrentUser):
    return ok(
        service.batch_save(
            db, user, asset_ids=body.asset_ids, folder_id=body.folder_id, tags=body.tags
        )
    )


@router.post("/canvas-studio/upload/image")
async def canvas_upload_image(db: DbSession, user: CurrentUser, file: UploadFile = File(...)):
    return ok(await studio.save_upload(db, user, file, asset_type="image", purpose="reference"))


@router.post("/canvas-studio/upload/video")
async def canvas_upload_video(db: DbSession, user: CurrentUser, file: UploadFile = File(...)):
    return ok(await studio.save_upload(db, user, file, asset_type="video", purpose="source_video"))


@router.post("/canvas-studio/upload/audio")
async def canvas_upload_audio(db: DbSession, user: CurrentUser, file: UploadFile = File(...)):
    return ok(await studio.save_upload(db, user, file, asset_type="audio", purpose="reference"))
