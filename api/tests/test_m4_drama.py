"""M4 一键成片：项目 / 剧本解析 / 分镜 / 镜头生成 / 时间线 / 导出 / 流水线。"""

from __future__ import annotations

import io
import random

from PIL import Image
from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import DramaShot, Task
from app.modules.tasks import service as tasks

SCRIPT = """
第1集 雪夜
雪夜，城市天台。少女站在栏杆边。远处的霓虹在雾里散开。她握紧手里的旧表。

第2集 追踪
清晨，街道空无一人。脚步声从巷口传来。她回头看见一个影子。
"""


def _phone() -> str:
    return "137" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _user(client, *, credits: int = 3000) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": _phone(), "password": "Test123456", "display_name": "成片测试"},
    )
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
    if credits:
        order = client.post("/api/v1/orders/credit-pack", json={"points": credits}, headers=h).json()["data"]
        client.post(f"/api/v1/pay/mock/{order['order_no']}/paid")
    return h


def _project(client, h: dict, name: str = "M4 测试短剧") -> dict:
    r = client.post(
        "/api/v1/drama/projects",
        json={
            "name": name,
            "style": "2.5d",
            "aspect_ratio": "9:16",
            "duration_mode": "auto",
            "max_shot_seconds": 30,
            "default_resolution": "720P",
            "world_name": "雪夜都市",
            "world_desc": "霓虹与雪，少女与旧表",
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _prepared(client, h: dict) -> tuple[dict, list[dict], dict]:
    project = _project(client, h)
    r = client.post(
        f"/api/v1/drama/projects/{project['id']}/script/import",
        json={"text": SCRIPT, "reset": True},
        headers=h,
    )
    assert r.status_code == 200, r.text
    episodes = r.json()["data"]
    r = client.post(
        f"/api/v1/drama/projects/{project['id']}/script/parse", json={}, headers=h
    )
    assert r.status_code == 200, r.text
    storyboard = client.get(
        f"/api/v1/drama/projects/{project['id']}/storyboard", headers=h
    ).json()["data"]
    return project, episodes, storyboard


def test_project_script_parse_and_assets(client):
    h = _user(client)
    project, episodes, storyboard = _prepared(client, h)

    assert len(episodes) == 2
    assert episodes[0]["episode_no"] == 1 and episodes[0]["word_count"] > 10
    assert len(storyboard["episodes"]) == 2
    first = storyboard["episodes"][0]
    assert first["scenes"] and first["scenes"][0]["shots"]
    shots = [s for sc in first["scenes"] for s in sc["shots"]]
    assert len(shots) >= 3
    assert "雪夜" in (shots[0]["prompt"] or "")

    # 角色资产 + 形象图
    img = Image.new("RGB", (64, 64), (80, 40, 120))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    up = client.post(
        "/api/v1/image-studio/upload/image",
        headers=h,
        files={"file": ("char.png", buf.getvalue(), "image/png")},
    ).json()["data"]
    asset = client.post(
        f"/api/v1/drama/projects/{project['id']}/assets",
        json={
            "asset_type": "character",
            "name": "少女",
            "description": "黑发，白色外套",
            "prompt": "雪夜里的少女，黑发，白色外套",
            "main_image_asset_id": up["asset_id"],
            "episode_ids": [1, 2],
        },
        headers=h,
    )
    assert asset.status_code == 200, asset.text
    asset_data = asset.json()["data"]
    assert asset_data["main_image_url"] == up["url"]

    # 镜头关联资产
    patched = client.patch(
        f"/api/v1/drama/projects/{project['id']}/shots/{shots[0]['id']}",
        json={"refs": [{"asset_id": asset_data["id"], "type": "character"}]},
        headers=h,
    )
    assert patched.status_code == 200, patched.text

    approve = client.post(
        f"/api/v1/drama/projects/{project['id']}/episodes/{episodes[0]['id']}/approve",
        json={"approved": True},
        headers=h,
    )
    assert approve.status_code == 200
    approved = client.post(
        f"/api/v1/drama/projects/{project['id']}/episodes/{episodes[0]['id']}/storyboard/approve",
        headers=h,
    )
    assert approved.status_code == 200, approved.text

    overview = client.get(
        f"/api/v1/drama/projects/{project['id']}/overview", headers=h
    ).json()["data"]
    assert overview["project"]["episode_count"] == 2
    assert overview["steps"][0]["status"] == "succeeded"
    assert overview["steps"][1]["stats"]["characters"] == 1
    assert overview["steps"][2]["stats"]["shots"] >= 3


def test_shot_generate_timeline_and_export(client):
    h = _user(client)
    project, episodes, storyboard = _prepared(client, h)
    episode = storyboard["episodes"][0]
    shot = episode["scenes"][0]["shots"][0]

    gen = client.post(
        f"/api/v1/drama/projects/{project['id']}/shots/{shot['id']}/generate", headers=h
    )
    assert gen.status_code == 200, gen.text
    task_no = gen.json()["data"]["task_no"]
    with session_scope() as db:
        task = db.execute(select(Task).where(Task.task_no == task_no)).scalar_one()
        assert task.project_type == "drama"
        assert task.params["drama_shot_id"] == shot["id"]
        task_id = task.id
    tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)

    versions = client.get(
        f"/api/v1/drama/projects/{project['id']}/shots/{shot['id']}/versions", headers=h
    ).json()["data"]
    assert len(versions) == 1
    assert versions[0]["is_selected"] is True
    assert versions[0]["video_url"].endswith(".mp4") or "/static/" in versions[0]["video_url"]

    with session_scope() as db:
        row = db.get(DramaShot, shot["id"])
        assert row.status == "done"

    board = client.get(
        f"/api/v1/drama/projects/{project['id']}/storyboard", headers=h
    ).json()["data"]
    board_shot = board["episodes"][0]["scenes"][0]["shots"][0]
    assert board_shot["versions"] and board_shot["versions"][0]["video_url"]

    timeline = client.post(
        f"/api/v1/drama/projects/{project['id']}/episodes/{episode['id']}/timeline/build",
        headers=h,
    )
    assert timeline.status_code == 200, timeline.text
    items = timeline.json()["data"]["items"]
    assert len(items) == 1 and items[0]["shot_id"] == shot["id"]

    exported = client.post(
        f"/api/v1/drama/projects/{project['id']}/episodes/{episode['id']}/export",
        headers=h,
    )
    assert exported.status_code == 200, exported.text
    data = exported.json()["data"]
    assert data["status"] == "succeeded" and data["url"].startswith("/static/")
    assert data["size_bytes"] > 0

    exports = client.get(
        f"/api/v1/drama/projects/{project['id']}/exports", headers=h
    ).json()["data"]
    assert len(exports) == 1


def test_pipeline_start_approve_cancel_and_estimate(client):
    h = _user(client)
    project, episodes, _ = _prepared(client, h)

    estimate = client.post(
        f"/api/v1/drama/projects/{project['id']}/estimate", headers=h
    ).json()["data"]
    assert estimate["shots"] >= 1 and estimate["per_shot_points"] > 0

    started = client.post(
        f"/api/v1/drama/projects/{project['id']}/pipeline/start",
        json={"mode": "auto_gate"},
        headers=h,
    )
    assert started.status_code == 200, started.text
    state = started.json()["data"]
    assert state["run"]["status"] == "awaiting_review"
    assert any(s["step_key"] == "script_parse" and s["status"] == "succeeded" for s in state["steps"])

    approved = client.post(
        f"/api/v1/drama/projects/{project['id']}/pipeline/steps/storyboard/approve",
        headers=h,
    )
    assert approved.status_code == 200, approved.text
    state = approved.json()["data"]
    assert state["run"]["current_step"] == "shot_video"

    canceled = client.post(
        f"/api/v1/drama/projects/{project['id']}/pipeline/cancel", headers=h
    )
    assert canceled.status_code == 200
    assert canceled.json()["data"]["run"]["status"] == "canceled"
