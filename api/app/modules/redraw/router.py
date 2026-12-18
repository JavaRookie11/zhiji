from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Query, UploadFile
from pydantic import BaseModel, Field

from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.modules.redraw import service
from app.modules.studio import service as studio

router = APIRouter(tags=["redraw"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    cover_url: str | None = None


class ProjectPatchIn(BaseModel):
    name: str | None = None
    cover_url: str | None = None


class EpisodeIn(BaseModel):
    name: str = ""
    source_video_asset_id: int


class EpisodePatchIn(BaseModel):
    name: str | None = None
    source_video_asset_id: int | None = None


class AssetIn(BaseModel):
    asset_type: str = "character"
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    image_asset_id: int | None = None


class AssetPatchIn(BaseModel):
    name: str | None = None
    description: str | None = None
    voice_id: str | None = None
    image_asset_id: int | None = None
    replace_image_asset_id: int | None = None


class ReplaceIn(BaseModel):
    prompt: str | None = None
    image_asset_id: int | None = None


class InferIn(BaseModel):
    segment_seconds: int = 3
    replace: bool = True


class SegmentIn(BaseModel):
    prompt: str = ""
    start_ms: int | None = None
    end_ms: int | None = None
    source_video_url: str | None = None


class SegmentPatchIn(BaseModel):
    prompt: str | None = None
    refs: list[dict[str, Any]] | None = None
    video_settings: dict[str, Any] | None = None
    source_video_url: str | None = None
    use_source_video: bool | None = None
    start_ms: int | None = None
    end_ms: int | None = None


class SortIn(BaseModel):
    direction: str = "up"


class VoiceIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    voice_id: str | None = None
    sample_url: str | None = None
    remark: str | None = None


# ---------------------------------------------------------------- 项目 / 统计

@router.get("/redraw-studio/stats")
def redraw_stats(db: DbSession, user: CurrentUser):
    return ok(service.stats(db, user))


@router.get("/redraw-studio/projects")
def list_projects(
    db: DbSession,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    keyword: str | None = None,
):
    return ok(
        service.list_projects(
            db, user, page=page, page_size=page_size, status=status, keyword=keyword
        )
    )


@router.post("/redraw-studio/projects")
def create_project(db: DbSession, user: CurrentUser, payload: ProjectIn):
    return ok(service.create_project(db, user, payload.name, payload.cover_url))


@router.get("/redraw-studio/projects/{project_id}")
def project_detail(db: DbSession, user: CurrentUser, project_id: int):
    return ok(service.project_detail(db, user, project_id))


@router.patch("/redraw-studio/projects/{project_id}")
def patch_project(db: DbSession, user: CurrentUser, project_id: int, payload: ProjectPatchIn):
    return ok(service.patch_project(db, user, project_id, payload.model_dump(exclude_unset=True)))


@router.delete("/redraw-studio/projects/{project_id}")
def delete_project(db: DbSession, user: CurrentUser, project_id: int):
    service.delete_project(db, user, project_id)
    return ok({"deleted": True})


@router.get("/redraw-studio/projects/{project_id}/preset")
def export_preset(db: DbSession, user: CurrentUser, project_id: int):
    return ok(service.export_preset(db, user, project_id))


# ---------------------------------------------------------------- 上传 / 剧集

@router.post("/redraw-studio/upload/video")
async def upload_video(db: DbSession, user: CurrentUser, file: UploadFile = File(...)):
    return ok(
        await studio.save_upload(db, user, file, asset_type="video", purpose="source_video")
    )


@router.get("/redraw-studio/projects/{project_id}/episodes")
def list_episodes(db: DbSession, user: CurrentUser, project_id: int):
    return ok(service.list_episodes(db, user, project_id))


@router.post("/redraw-studio/projects/{project_id}/episodes")
def create_episode(db: DbSession, user: CurrentUser, project_id: int, payload: EpisodeIn):
    return ok(
        service.create_episode(
            db,
            user,
            project_id,
            name=payload.name,
            source_video_asset_id=payload.source_video_asset_id,
        )
    )


@router.patch("/redraw-studio/episodes/{episode_id}")
def patch_episode(db: DbSession, user: CurrentUser, episode_id: int, payload: EpisodePatchIn):
    return ok(service.patch_episode(db, user, episode_id, payload.model_dump(exclude_unset=True)))


@router.delete("/redraw-studio/episodes/{episode_id}")
def delete_episode(db: DbSession, user: CurrentUser, episode_id: int):
    service.delete_episode(db, user, episode_id)
    return ok({"deleted": True})


@router.post("/redraw-studio/episodes/{episode_id}/extract-assets")
def extract_assets(db: DbSession, user: CurrentUser, episode_id: int):
    return ok(service.extract_assets(db, user, episode_id))


@router.get("/redraw-studio/episodes/{episode_id}/extract-status")
def extract_status(db: DbSession, user: CurrentUser, episode_id: int):
    return ok(service.extract_status(db, user, episode_id))


# ---------------------------------------------------------------- 资产 / 音色

@router.get("/redraw-studio/episodes/{episode_id}/assets")
def list_assets(
    db: DbSession,
    user: CurrentUser,
    episode_id: int,
    asset_type: str | None = None,
    scope: str = Query("episode"),
):
    return ok(
        service.list_assets(db, user, episode_id, asset_type=asset_type, scope=scope)
    )


@router.post("/redraw-studio/episodes/{episode_id}/assets")
def create_asset(db: DbSession, user: CurrentUser, episode_id: int, payload: AssetIn):
    return ok(
        service.create_asset(
            db,
            user,
            episode_id,
            asset_type=payload.asset_type,
            name=payload.name,
            description=payload.description,
            image_asset_id=payload.image_asset_id,
        )
    )


@router.patch("/redraw-studio/assets/{asset_id}")
def patch_asset(db: DbSession, user: CurrentUser, asset_id: int, payload: AssetPatchIn):
    return ok(service.patch_asset(db, user, asset_id, payload.model_dump(exclude_unset=True)))


@router.delete("/redraw-studio/assets/{asset_id}")
def delete_asset(db: DbSession, user: CurrentUser, asset_id: int):
    service.delete_asset(db, user, asset_id)
    return ok({"deleted": True})


@router.post("/redraw-studio/assets/{asset_id}/replace")
def replace_asset(db: DbSession, user: CurrentUser, asset_id: int, payload: ReplaceIn):
    return ok(
        service.replace_asset(
            db, user, asset_id, prompt=payload.prompt, image_asset_id=payload.image_asset_id
        )
    )


@router.get("/redraw-studio/assets/{asset_id}/generate-history")
def asset_history(db: DbSession, user: CurrentUser, asset_id: int):
    return ok(service.asset_history(db, user, asset_id))


@router.get("/redraw-studio/voices")
def voices(db: DbSession, user: CurrentUser):
    return ok(service.voice_library(db, user))


@router.post("/redraw-studio/voices")
def create_voice(db: DbSession, user: CurrentUser, payload: VoiceIn):
    return ok(
        service.create_voice(
            db,
            user,
            name=payload.name,
            voice_id=payload.voice_id,
            sample_url=payload.sample_url,
            remark=payload.remark,
        )
    )


# ---------------------------------------------------------------- 分镜

@router.post("/redraw-studio/episodes/{episode_id}/storyboard/infer-segment")
def infer_segments(db: DbSession, user: CurrentUser, episode_id: int, payload: InferIn):
    return ok(
        service.infer_segments(
            db, user, episode_id, segment_seconds=payload.segment_seconds, replace=payload.replace
        )
    )


@router.get("/redraw-studio/episodes/{episode_id}/storyboard")
def storyboard(db: DbSession, user: CurrentUser, episode_id: int):
    return ok(service.storyboard(db, user, episode_id))


@router.post("/redraw-studio/episodes/{episode_id}/storyboard/segments")
def create_segment(db: DbSession, user: CurrentUser, episode_id: int, payload: SegmentIn):
    return ok(
        service.create_segment(
            db,
            user,
            episode_id,
            prompt=payload.prompt,
            start_ms=payload.start_ms,
            end_ms=payload.end_ms,
            source_video_url=payload.source_video_url,
        )
    )


@router.patch("/redraw-studio/segments/{segment_id}")
def patch_segment(db: DbSession, user: CurrentUser, segment_id: int, payload: SegmentPatchIn):
    return ok(service.patch_segment(db, user, segment_id, payload.model_dump(exclude_unset=True)))


@router.delete("/redraw-studio/segments/{segment_id}")
def delete_segment(db: DbSession, user: CurrentUser, segment_id: int):
    service.delete_segment(db, user, segment_id)
    return ok({"deleted": True})


@router.put("/redraw-studio/segments/{segment_id}/prompt")
def put_prompt(db: DbSession, user: CurrentUser, segment_id: int, payload: dict[str, Any]):
    return ok(service.patch_segment(db, user, segment_id, {"prompt": payload.get("prompt", "")}))


@router.put("/redraw-studio/segments/{segment_id}/refs")
def put_refs(db: DbSession, user: CurrentUser, segment_id: int, payload: dict[str, Any]):
    return ok(service.patch_segment(db, user, segment_id, {"refs": payload.get("refs", [])}))


@router.put("/redraw-studio/segments/{segment_id}/video-settings")
def put_video_settings(db: DbSession, user: CurrentUser, segment_id: int, payload: dict[str, Any]):
    return ok(service.patch_segment(db, user, segment_id, {"video_settings": payload}))


@router.put("/redraw-studio/segments/{segment_id}/source-video")
def put_source_video(db: DbSession, user: CurrentUser, segment_id: int, payload: dict[str, Any]):
    return ok(
        service.patch_segment(
            db, user, segment_id, {"source_video_url": payload.get("source_video_url", "")}
        )
    )


@router.post("/redraw-studio/segments/{segment_id}/sort")
def sort_segment(db: DbSession, user: CurrentUser, segment_id: int, payload: SortIn):
    return ok(service.sort_segment(db, user, segment_id, payload.direction))


@router.post("/redraw-studio/segments/{segment_id}/generate")
def generate_segment(db: DbSession, user: CurrentUser, segment_id: int):
    segment = service.get_segment(db, user, segment_id)
    return ok(service.generate_segment(db, user, segment))


@router.get("/redraw-studio/segments/{segment_id}/generate/status")
def generate_status(db: DbSession, user: CurrentUser, segment_id: int):
    return ok(service.generate_status(db, user, segment_id))


@router.post("/redraw-studio/segments/{segment_id}/generate/cancel")
def cancel_generate(db: DbSession, user: CurrentUser, segment_id: int):
    return ok(service.cancel_generate(db, user, segment_id))


@router.post("/redraw-studio/segments/{segment_id}/subtitle-erase")
def subtitle_erase(db: DbSession, user: CurrentUser, segment_id: int):
    return ok(service.process_source(db, user, segment_id, "subtitle_erase"))


@router.post("/redraw-studio/segments/{segment_id}/enhance")
def enhance(db: DbSession, user: CurrentUser, segment_id: int):
    return ok(service.process_source(db, user, segment_id, "enhance"))
