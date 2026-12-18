"""M5 我的转绘：项目 / 剧集 / 资产提取与替换 / 分镜反推 / 重绘生成 / 去字幕。"""

from __future__ import annotations

import random
from pathlib import Path

from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import RedrawSegment, Task
from app.modules.tasks import service as tasks

MOCK_VIDEO = Path(__file__).resolve().parents[1] / "app" / "static" / "mock" / "video-1.mp4"


def _phone() -> str:
    return "136" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _user(client, *, credits: int = 3000) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": _phone(), "password": "Test123456", "display_name": "转绘测试"},
    )
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
    if credits:
        order = client.post(
            "/api/v1/orders/credit-pack", json={"points": credits}, headers=h
        ).json()["data"]
        client.post(f"/api/v1/pay/mock/{order['order_no']}/paid")
    return h


def _project(client, h: dict, name: str = "M5 测试转绘") -> dict:
    r = client.post("/api/v1/redraw-studio/projects", json={"name": name}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _episode(client, h: dict, project_id: int) -> dict:
    data = MOCK_VIDEO.read_bytes()
    up = client.post(
        "/api/v1/redraw-studio/upload/video",
        files={"file": ("ep.mp4", data, "video/mp4")},
        headers=h,
    )
    assert up.status_code == 200, up.text
    asset_id = up.json()["data"]["asset_id"]
    r = client.post(
        f"/api/v1/redraw-studio/projects/{project_id}/episodes",
        json={"name": "第1集", "source_video_asset_id": asset_id},
        headers=h,
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_project_episode_assets_and_replace(client):
    h = _user(client)
    project = _project(client, h)
    assert project["stats"]["episodes"] == 0

    ep = _episode(client, h, project["id"])
    assert ep["source_video_url"].startswith("/static/uploads/")
    assert ep["status"] == "uploaded"

    detail = client.get(f"/api/v1/redraw-studio/projects/{project['id']}", headers=h).json()["data"]
    assert len(detail["episodes"]) == 1
    assert detail["stats"]["episodes"] == 1

    ex = client.post(
        f"/api/v1/redraw-studio/episodes/{ep['id']}/extract-assets", headers=h
    )
    assert ex.status_code == 200, ex.text
    assert ex.json()["data"]["asset_count"] == 3

    assets = client.get(
        f"/api/v1/redraw-studio/episodes/{ep['id']}/assets", headers=h
    ).json()["data"]
    assert {a["asset_type"] for a in assets} == {"character", "prop", "scene"}
    character = next(a for a in assets if a["asset_type"] == "character")
    assert character["image_url"].startswith("/static/")

    replaced = client.post(
        f"/api/v1/redraw-studio/assets/{character['id']}/replace",
        json={"prompt": "银发、白色风衣"},
        headers=h,
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["data"]["replace_image_url"].startswith("/static/")
    assert replaced.json()["data"]["status"] == "replaced"

    stats = client.get("/api/v1/redraw-studio/stats", headers=h).json()["data"]
    assert stats["projects"] >= 1
    assert stats["episodes"] >= 1

    voices = client.get("/api/v1/redraw-studio/voices", headers=h).json()["data"]
    assert len(voices) >= 4


def test_storyboard_infer_generate_and_process(client):
    h = _user(client)
    project = _project(client, h)
    ep = _episode(client, h, project["id"])
    client.post(f"/api/v1/redraw-studio/episodes/{ep['id']}/extract-assets", headers=h)

    board = client.post(
        f"/api/v1/redraw-studio/episodes/{ep['id']}/storyboard/infer-segment",
        json={"segment_seconds": 3},
        headers=h,
    )
    assert board.status_code == 200, board.text
    segments = board.json()["data"]["segments"]
    assert len(segments) >= 1
    assert segments[0]["prompt"]
    assert segments[0]["refs"]

    seg = segments[0]
    patched = client.patch(
        f"/api/v1/redraw-studio/segments/{seg['id']}",
        json={"prompt": "保持动作，替换为雪夜霓虹场景"},
        headers=h,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["prompt"].startswith("保持动作")

    gen = client.post(f"/api/v1/redraw-studio/segments/{seg['id']}/generate", headers=h)
    assert gen.status_code == 200, gen.text
    task_no = gen.json()["data"]["task_no"]
    with session_scope() as db:
        task = db.execute(select(Task).where(Task.task_no == task_no)).scalar_one()
        assert task.project_type == "redraw"
        assert task.params["redraw_segment_id"] == seg["id"]
        task_id = task.id
    tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)

    status = client.get(
        f"/api/v1/redraw-studio/segments/{seg['id']}/generate/status", headers=h
    ).json()["data"]
    assert status["status"] == "done"
    assert status["video_url"].endswith(".mp4")
    assert status["versions"]

    with session_scope() as db:
        row = db.get(RedrawSegment, seg["id"])
        assert row.status == "done"

    processed = client.post(
        f"/api/v1/redraw-studio/segments/{seg['id']}/subtitle-erase", headers=h
    )
    assert processed.status_code == 200, processed.text
    assert processed.json()["data"]["url"].startswith("/static/uploads/derived/")

    board2 = client.get(
        f"/api/v1/redraw-studio/episodes/{ep['id']}/storyboard", headers=h
    ).json()["data"]
    assert board2["segments"][0]["current_video_url"].endswith(".mp4")
