from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, Header, Query, UploadFile
from pydantic import BaseModel, Field

from app.core.deps import CurrentUser, DbSession
from app.core.errors import param_error
from app.core.response import ok
from app.modules.registry import service as registry
from app.modules.studio import service as studio
from app.modules.tasks import service as tasks

router = APIRouter(tags=["studio"])

IMAGE_CAPS = ("text_to_image", "image_to_image")
VIDEO_CAPS = ("text_to_video", "image_to_video")


class ImageGenerateIn(BaseModel):
    model_key: str
    prompt: str = Field(min_length=1, max_length=100000)
    size: str | None = None
    quality: str | None = None
    max_images: int = Field(default=1, ge=1, le=8)
    # 旧字段：只报数量。传了 reference_asset_ids 时以实际素材数为准
    reference_image_count: int = Field(default=0, ge=0, le=16)
    # 参考图素材 id（上传或历史生成所得），后端会校验归属并把地址一起交给模型
    reference_asset_ids: list[int] = Field(default_factory=list, max_length=16)
    mock_fail: bool = False


class VideoGenerateIn(BaseModel):
    model_key: str
    prompt: str = Field(min_length=1, max_length=100000)
    duration: int = Field(default=5, ge=1, le=60)
    resolution: str | None = None
    aspect_ratio: str | None = None
    has_audio: bool = False
    reference_image_count: int = Field(default=0, ge=0, le=16)
    reference_asset_ids: list[int] = Field(default_factory=list, max_length=16)
    # 首帧图生视频：必须是图片素材，且模型要支持 supports_first_frame
    first_frame_asset_id: int | None = None
    mock_fail: bool = False


class ComplianceItem(BaseModel):
    asset_id: int | None = None
    url: str | None = None
    format: str | None = None
    width: int | None = None
    height: int | None = None
    size_bytes: int | None = None


def _models(db, caps: tuple[str, ...]) -> list[dict[str, Any]]:
    out = []
    for cap in caps:
        for m in registry.list_models(db, capability=cap):
            pricing = None
            try:
                pricing = registry.get_pricing(db, m.id)
            except Exception:  # noqa: BLE001
                pass
            out.append(registry.model_to_dict(m, pricing))
    return out


# ------------------------------------------------------------ 模型


@router.get("/image-studio/models")
def image_models(db: DbSession):
    return ok(_models(db, IMAGE_CAPS))


@router.get("/video-studio/models")
def video_models(db: DbSession):
    return ok(_models(db, VIDEO_CAPS))


# ------------------------------------------------------------ 生成


@router.post("/image-studio/generate")
def image_generate(
    body: ImageGenerateIn,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    refs = studio.resolve_reference_assets(db, user, body.reference_asset_ids, expected_type="image")
    params = body.model_dump(
        exclude={"model_key", "reference_asset_ids", "reference_image_count"}, exclude_none=True
    )
    # 传了素材 id 就以实际素材数为准，不接受前端自报的数量
    params["reference_image_count"] = len(refs) if refs else body.reference_image_count
    if refs:
        params["reference_assets"] = refs
    task, created = tasks.create_task(
        db, user=user, biz_type="image", model_key=body.model_key, params=params,
        idempotency_key=idempotency_key, project_type="image_studio",
    )
    return ok(
        {
            "task_no": task.task_no,
            "status": task.status,
            "estimated_points": task.estimated_points,
            "created": created,
        }
    )


@router.post("/video-studio/generate")
def video_generate(
    body: VideoGenerateIn,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    refs = studio.resolve_reference_assets(db, user, body.reference_asset_ids, expected_type="image")
    first_frame = None
    if body.first_frame_asset_id is not None:
        if body.first_frame_asset_id in (body.reference_asset_ids or []):
            raise param_error("首帧图不要同时出现在参考图列表里")
        first_frame = studio.resolve_reference_assets(
            db, user, [body.first_frame_asset_id], expected_type="image"
        )[0]

    params = body.model_dump(
        exclude={
            "model_key",
            "reference_asset_ids",
            "reference_image_count",
            "first_frame_asset_id",
        },
        exclude_none=True,
    )
    ref_count = len(refs) + (1 if first_frame else 0)
    params["reference_image_count"] = ref_count if (refs or first_frame) else body.reference_image_count
    if refs:
        params["reference_assets"] = refs
    if first_frame:
        params["first_frame"] = first_frame
    task, created = tasks.create_task(
        db, user=user, biz_type="video", model_key=body.model_key, params=params,
        idempotency_key=idempotency_key, project_type="video_studio",
    )
    return ok(
        {
            "task_no": task.task_no,
            "status": task.status,
            "estimated_points": task.estimated_points,
            "created": created,
        }
    )


# ------------------------------------------------------------ 记录 / 任务（沿用参考站路径语义）


@router.get("/image-studio/records")
def image_records(
    db: DbSession,
    user: CurrentUser,
    q: str | None = None,
    cursor: int | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    return ok(studio.list_records(db, user, "image", q=q, cursor=cursor, limit=limit))


@router.get("/video-studio/records")
def video_records(
    db: DbSession,
    user: CurrentUser,
    q: str | None = None,
    cursor: int | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    return ok(studio.list_records(db, user, "video", q=q, cursor=cursor, limit=limit))


@router.delete("/image-studio/records/{task_no}")
def image_record_delete(task_no: str, db: DbSession, user: CurrentUser):
    studio.delete_record(db, user, task_no)
    return ok()


@router.delete("/video-studio/records/{task_no}")
def video_record_delete(task_no: str, db: DbSession, user: CurrentUser):
    studio.delete_record(db, user, task_no)
    return ok()


@router.get("/image-studio/tasks/{task_no}")
def image_task(task_no: str, db: DbSession, user: CurrentUser):
    return ok(tasks.task_to_dict(tasks.get_task(db, user, task_no)))


@router.get("/video-studio/tasks/{task_no}")
def video_task(task_no: str, db: DbSession, user: CurrentUser):
    return ok(tasks.task_to_dict(tasks.get_task(db, user, task_no)))


@router.post("/image-studio/tasks/{task_no}/cancel")
def image_task_cancel(task_no: str, db: DbSession, user: CurrentUser):
    return ok(tasks.task_to_dict(tasks.cancel_task(db, user, task_no)))


@router.post("/video-studio/tasks/{task_no}/cancel")
def video_task_cancel(task_no: str, db: DbSession, user: CurrentUser):
    return ok(tasks.task_to_dict(tasks.cancel_task(db, user, task_no)))


# ------------------------------------------------------------ 下载


@router.get("/images/{asset_id}/download")
def image_download(asset_id: int, db: DbSession, user: CurrentUser):
    return ok(studio.asset_download(db, user, asset_id, "image"))


@router.get("/videos/{asset_id}/download")
def video_download(asset_id: int, db: DbSession, user: CurrentUser):
    return ok(studio.asset_download(db, user, asset_id, "video"))


# ------------------------------------------------------------ 上传


@router.post("/image-studio/upload/image")
async def upload_image(
    db: DbSession, user: CurrentUser, file: UploadFile = File(...)
):
    return ok(await studio.save_upload(db, user, file, asset_type="image", purpose="reference"))


@router.post("/video-studio/upload/image")
async def upload_video_image(
    db: DbSession, user: CurrentUser, file: UploadFile = File(...)
):
    return ok(await studio.save_upload(db, user, file, asset_type="image", purpose="reference"))


@router.post("/video-studio/upload/video")
async def upload_video(
    db: DbSession, user: CurrentUser, file: UploadFile = File(...)
):
    return ok(await studio.save_upload(db, user, file, asset_type="video", purpose="source_video"))


@router.post("/video-studio/upload/audio")
async def upload_audio(
    db: DbSession, user: CurrentUser, file: UploadFile = File(...)
):
    return ok(await studio.save_upload(db, user, file, asset_type="audio", purpose="reference"))


# ------------------------------------------------------------ Seedance 素材合规


@router.post("/video-studio/reference-assets/seedance-compliance")
def seedance_compliance(items: list[ComplianceItem]):
    return ok(studio.check_seedance_compliance([i.model_dump() for i in items]))
