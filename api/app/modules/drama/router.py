from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.core.deps import CurrentUser, DbSession
from app.core.response import ok
from app.modules.drama import service

router = APIRouter(tags=["drama"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    style: str = "realistic"
    aspect_ratio: str = "9:16"
    duration_mode: str = "auto"
    duration_value: int | None = None
    max_shot_seconds: int = 30
    default_video_model_id: int | None = None
    default_resolution: str = "720P"
    script_source: str = "upload"
    episode_range: str | None = None
    world_name: str | None = None
    world_desc: str | None = None
    style_ref: str | None = None


class ProjectPatchIn(BaseModel):
    name: str | None = None
    style: str | None = None
    aspect_ratio: str | None = None
    default_video_model_id: int | None = None
    default_resolution: str | None = None
    max_shot_seconds: int | None = None
    world_name: str | None = None
    world_desc: str | None = None
    style_ref: str | None = None
    episode_range: str | None = None
    cover_url: str | None = None


class ScriptIn(BaseModel):
    text: str = Field(min_length=1, max_length=2_000_000)
    reset: bool = True


class EpisodePatchIn(BaseModel):
    title: str | None = None
    script_text: str | None = None


class ApproveIn(BaseModel):
    approved: bool = True


class ParseIn(BaseModel):
    episode_id: int | None = None


class AssetIn(BaseModel):
    asset_type: str = "character"
    name: str = Field(min_length=1, max_length=64)
    description: str | None = None
    prompt: str | None = None
    background: str | None = None
    main_image_asset_id: int | None = None
    episode_ids: list[int] = Field(default_factory=list)


class AssetPatchIn(BaseModel):
    name: str | None = None
    description: str | None = None
    prompt: str | None = None
    background: str | None = None
    main_image_asset_id: int | None = None
    episode_ids: list[int] | None = None


class ShotIn(BaseModel):
    scene_id: int
    script_text: str | None = None
    prompt: str | None = None


class ShotPatchIn(BaseModel):
    script_text: str | None = None
    prompt: str | None = None
    duration_sec: int | None = None
    resolution: str | None = None
    video_model_id: int | None = None
    confirm_status: str | None = None
    status: str | None = None
    refs: list[dict[str, Any]] | None = None


class GeneratePendingIn(BaseModel):
    limit: int = Field(default=5, ge=1, le=20)
    episode_id: int | None = None


class PipelineStartIn(BaseModel):
    mode: str = "auto_gate"


# ------------------------------------------------------------ 项目


@router.get("/drama/projects")
def projects(
    db: DbSession,
    user: CurrentUser,
    keyword: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return ok(service.list_projects(db, user, keyword=keyword, page=page, page_size=page_size))


@router.post("/drama/projects")
def project_create(body: ProjectIn, db: DbSession, user: CurrentUser):
    project = service.create_project(db, user, body.model_dump())
    return ok(service.project_to_dict(project, counts=service._project_counts(db, project.id)))


@router.get("/drama/projects/{project_id}")
def project_get(project_id: int, db: DbSession, user: CurrentUser):
    return ok(
        service.project_to_dict(
            service.get_project(db, user, project_id),
            counts=service._project_counts(db, project_id),
        )
    )


@router.patch("/drama/projects/{project_id}")
def project_patch(project_id: int, body: ProjectPatchIn, db: DbSession, user: CurrentUser):
    project = service.patch_project(db, user, project_id, body.model_dump(exclude_unset=True))
    return ok(service.project_to_dict(project, counts=service._project_counts(db, project_id)))


@router.delete("/drama/projects/{project_id}")
def project_delete(project_id: int, db: DbSession, user: CurrentUser):
    service.delete_project(db, user, project_id)
    return ok()


@router.get("/drama/projects/{project_id}/overview")
def project_overview(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.overview(db, user, project_id))


@router.post("/drama/projects/{project_id}/estimate")
def project_estimate(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.estimate_project(db, user, project_id))


# ------------------------------------------------------------ 剧本 / 剧集


@router.get("/drama/projects/{project_id}/episodes")
def episodes(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.list_episodes(db, user, project_id))


@router.post("/drama/projects/{project_id}/script/import")
def script_import(project_id: int, body: ScriptIn, db: DbSession, user: CurrentUser):
    rows = service.import_script(db, user, project_id, body.text, reset=body.reset)
    return ok([service.episode_to_dict(e) for e in rows])


@router.patch("/drama/projects/{project_id}/episodes/{episode_id}")
def episode_patch(
    project_id: int, episode_id: int, body: EpisodePatchIn, db: DbSession, user: CurrentUser
):
    episode = service.patch_episode(
        db, user, project_id, episode_id, body.model_dump(exclude_unset=True)
    )
    return ok(service.episode_to_dict(episode))


@router.post("/drama/projects/{project_id}/episodes/{episode_id}/approve")
def episode_approve(
    project_id: int, episode_id: int, body: ApproveIn, db: DbSession, user: CurrentUser
):
    episode = service.approve_episode(db, user, project_id, episode_id, body.approved)
    return ok(service.episode_to_dict(episode))


@router.post("/drama/projects/{project_id}/script/parse")
def script_parse(project_id: int, body: ParseIn, db: DbSession, user: CurrentUser):
    return ok(service.parse_project(db, user, project_id, body.episode_id))


@router.get("/drama/projects/{project_id}/storyboard")
def storyboard(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    episode_id: int | None = None,
):
    return ok(service.get_storyboard(db, user, project_id, episode_id=episode_id))


@router.post("/drama/projects/{project_id}/episodes/{episode_id}/storyboard/approve")
def storyboard_approve(project_id: int, episode_id: int, db: DbSession, user: CurrentUser):
    return ok(service.approve_storyboard(db, user, project_id, episode_id))


# ------------------------------------------------------------ 资产


@router.get("/drama/projects/{project_id}/assets")
def assets(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.list_assets(db, user, project_id))


@router.post("/drama/projects/{project_id}/assets")
def asset_create(project_id: int, body: AssetIn, db: DbSession, user: CurrentUser):
    asset = service.create_asset(db, user, project_id, body.model_dump())
    return ok(service.asset_detail(db, asset))


@router.patch("/drama/projects/{project_id}/assets/{asset_id}")
def asset_patch(
    project_id: int, asset_id: int, body: AssetPatchIn, db: DbSession, user: CurrentUser
):
    asset = service.patch_asset(
        db, user, project_id, asset_id, body.model_dump(exclude_unset=True)
    )
    return ok(service.asset_detail(db, asset))


@router.delete("/drama/projects/{project_id}/assets/{asset_id}")
def asset_delete(project_id: int, asset_id: int, db: DbSession, user: CurrentUser):
    service.delete_asset(db, user, project_id, asset_id)
    return ok()


# ------------------------------------------------------------ 分镜 / 镜头


@router.post("/drama/projects/{project_id}/shots")
def shot_create(project_id: int, body: ShotIn, db: DbSession, user: CurrentUser):
    shot = service.add_shot(db, user, project_id, body.model_dump())
    return ok(service._shot_to_dict(shot))


@router.patch("/drama/projects/{project_id}/shots/{shot_id}")
def shot_patch(
    project_id: int, shot_id: int, body: ShotPatchIn, db: DbSession, user: CurrentUser
):
    shot = service.patch_shot(
        db, user, project_id, shot_id, body.model_dump(exclude_unset=True)
    )
    return ok(service._shot_to_dict(shot))


@router.delete("/drama/projects/{project_id}/shots/{shot_id}")
def shot_delete(project_id: int, shot_id: int, db: DbSession, user: CurrentUser):
    service.delete_shot(db, user, project_id, shot_id)
    return ok()


@router.post("/drama/projects/{project_id}/shots/{shot_id}/generate")
def shot_generate(project_id: int, shot_id: int, db: DbSession, user: CurrentUser):
    return ok(service.generate_shot_by_id(db, user, project_id, shot_id))


@router.post("/drama/projects/{project_id}/shots/generate-pending")
def shots_generate_pending(
    project_id: int, body: GeneratePendingIn, db: DbSession, user: CurrentUser
):
    return ok(
        service.generate_pending_shots(
            db, user, project_id, limit=body.limit, episode_id=body.episode_id
        )
    )


@router.get("/drama/projects/{project_id}/shots/{shot_id}/versions")
def shot_versions(project_id: int, shot_id: int, db: DbSession, user: CurrentUser):
    return ok(service.list_shot_versions(db, user, project_id, shot_id))


@router.post("/drama/projects/{project_id}/shots/{shot_id}/versions/{version_id}/select")
def shot_version_select(
    project_id: int, shot_id: int, version_id: int, db: DbSession, user: CurrentUser
):
    return ok(service.select_version(db, user, project_id, shot_id, version_id))


# ------------------------------------------------------------ 时间线 / 导出


@router.post("/drama/projects/{project_id}/episodes/{episode_id}/timeline/build")
def timeline_build(project_id: int, episode_id: int, db: DbSession, user: CurrentUser):
    return ok(service.build_timeline(db, user, project_id, episode_id))


@router.get("/drama/projects/{project_id}/episodes/{episode_id}/timeline")
def timeline_get(project_id: int, episode_id: int, db: DbSession, user: CurrentUser):
    return ok(service.get_timeline(db, user, project_id, episode_id))


@router.post("/drama/projects/{project_id}/episodes/{episode_id}/export")
def episode_export(project_id: int, episode_id: int, db: DbSession, user: CurrentUser):
    return ok(service.export_episode(db, user, project_id, episode_id))


@router.get("/drama/projects/{project_id}/exports")
def exports(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.list_exports(db, user, project_id))


# ------------------------------------------------------------ 流水线


@router.get("/drama/projects/{project_id}/pipeline")
def pipeline(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.pipeline_state(db, user, project_id))


@router.post("/drama/projects/{project_id}/pipeline/start")
def pipeline_start(project_id: int, body: PipelineStartIn, db: DbSession, user: CurrentUser):
    return ok(service.start_pipeline(db, user, project_id, mode=body.mode))


@router.post("/drama/projects/{project_id}/pipeline/cancel")
def pipeline_cancel(project_id: int, db: DbSession, user: CurrentUser):
    return ok(service.cancel_pipeline(db, user, project_id))


@router.post("/drama/projects/{project_id}/pipeline/steps/{step_key}/approve")
def pipeline_approve(project_id: int, step_key: str, db: DbSession, user: CurrentUser):
    return ok(service.approve_pipeline_step(db, user, project_id, step_key))
