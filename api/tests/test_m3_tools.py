"""M3 工具集：图像处理 / 视频后处理 / 语音·音乐·文本生成。"""

from __future__ import annotations

import io
import random
from pathlib import Path

from PIL import Image, ImageDraw
from sqlalchemy import select

from app.core.db import session_scope
from app.models.entities import Task
from app.modules.tasks import service as tasks

STATIC_MOCK = Path(__file__).resolve().parents[1] / "app" / "static" / "mock"


def _phone() -> str:
    return "136" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _user(client, *, credits: int = 0) -> dict:
    phone = _phone()
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "Test123456", "display_name": "工具集测试"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["data"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    if credits:
        order = client.post("/api/v1/orders/credit-pack", json={"points": credits}, headers=h).json()["data"]
        client.post(f"/api/v1/pay/mock/{order['order_no']}/paid")
    return h


def _image_bytes(width: int = 320, height: int = 180) -> bytes:
    img = Image.new("RGB", (width, height), (24, 30, 60))
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, width // 2, height - 20), fill=(220, 120, 60))
    draw.ellipse((width // 2, 40, width - 30, height - 30), fill=(80, 200, 160))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _upload_image(client, h: dict) -> int:
    r = client.post(
        "/api/v1/image-studio/upload/image",
        headers=h,
        files={"file": ("tool.png", _image_bytes(), "image/png")},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]["asset_id"]


def _upload_video(client, h: dict) -> int:
    data = (STATIC_MOCK / "video-1.mp4").read_bytes()
    r = client.post(
        "/api/v1/video-studio/upload/video",
        headers=h,
        files={"file": ("tool.mp4", data, "video/mp4")},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]["asset_id"]


def _project(client, h: dict) -> dict:
    r = client.post(
        "/api/v1/canvas-studio/projects", json={"name": f"工具测试{random.randint(100, 999)}"}, headers=h
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]["canvas"]


def _process(client, h: dict, asset_id: int, operation: str, params: dict | None = None):
    return client.post(
        "/api/v1/canvas-studio/image/process",
        json={"asset_id": asset_id, "operation": operation, "params": params or {}},
        headers=h,
    )


def test_image_process_operations(client):
    h = _user(client)
    asset_id = _upload_image(client, h)

    crop = _process(client, h, asset_id, "crop", {"aspect": "1:1"})
    assert crop.status_code == 200, crop.text
    cropped = crop.json()["data"]["assets"][0]
    assert (cropped["width"], cropped["height"]) == (180, 180)
    assert cropped["url"].startswith("/static/uploads/derived/")

    grid = _process(client, h, asset_id, "grid", {"rows": 2, "cols": 2})
    assert grid.status_code == 200, grid.text
    tiles = grid.json()["data"]["assets"]
    assert len(tiles) == 4
    assert (tiles[0]["width"], tiles[0]["height"]) == (160, 90)

    up = _process(client, h, asset_id, "upscale", {"scale": 2})
    assert (up.json()["data"]["assets"][0]["width"], up.json()["data"]["assets"][0]["height"]) == (640, 360)

    annotate = _process(
        client, h, asset_id, "annotate", {"text": "雪夜里的柴犬", "x": 0.05, "y": 0.8, "color": "#ffffff"}
    )
    assert annotate.status_code == 200, annotate.text

    matting = _process(client, h, asset_id, "matting", {"tolerance": 20})
    assert matting.status_code == 200, matting.text

    pano = _process(client, h, asset_id, "panorama", {"width": 2048})
    pano_asset = pano.json()["data"]["assets"][0]
    assert pano_asset["width"] == 2048 and pano_asset["height"] == 1024

    # 产出全部登记为 derived 素材
    assets = client.get("/api/v1/canvas-studio/assets", headers=h).json()["data"]["items"]
    derived = [a for a in assets if a["source"] == "derived"]
    assert len(derived) >= 8

    bad = _process(client, h, asset_id, "not-an-op")
    assert bad.status_code == 400

    other = _user(client)
    assert _process(client, other, asset_id, "crop", {"aspect": "1:1"}).status_code == 404


def test_video_process_operations(client):
    h = _user(client)
    asset_id = _upload_video(client, h)

    enhance = client.post(
        "/api/v1/canvas-studio/video/enhance",
        json={"asset_id": asset_id, "params": {"scale": 2}},
        headers=h,
    )
    assert enhance.status_code == 200, enhance.text
    video = enhance.json()["data"]["assets"][0]
    assert video["asset_type"] == "video" and video["url"].endswith(".mp4")
    assert video["size_bytes"] > 0 and video["thumbnail_url"]

    erase = client.post(
        "/api/v1/canvas-studio/video/subtitle-erase",
        json={"asset_id": asset_id, "params": {"ratio": 0.14}},
        headers=h,
    )
    assert erase.status_code == 200, erase.text

    remake = client.post(
        "/api/v1/canvas-studio/video/remake",
        json={"asset_id": asset_id, "params": {"zoom": 1.05}},
        headers=h,
    )
    assert remake.status_code == 200, remake.text

    # 图片素材不能走视频后处理
    image_id = _upload_image(client, h)
    bad = client.post(
        "/api/v1/canvas-studio/video/enhance", json={"asset_id": image_id, "params": {}}, headers=h
    )
    assert bad.status_code == 400


def test_canvas_generate_voice_music_text(client):
    h = _user(client, credits=2000)
    canvas = _project(client, h)

    cases = [
        ("voice", "minimax-tts", "你好，这里是画布语音节点", {}),
        ("music", "minimax-music", "一段雪夜氛围的钢琴 BGM", {}),
        ("text", "doubao-pro", "写一个雪夜天台的三镜头分镜", {"max_tokens": 400}),
    ]
    task_ids = []
    for kind, model_key, prompt, params in cases:
        r = client.post(
            f"/api/v1/canvas-studio/generate/{kind}",
            json={
                "canvas_id": canvas["id"],
                "node_id": f"n_{kind}",
                "model_key": model_key,
                "prompt": prompt,
                "params": params,
            },
            headers=h,
        )
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["estimated_points"] > 0
        with session_scope() as db:
            task = db.execute(select(Task).where(Task.task_no == data["task_no"])).scalar_one()
            task_ids.append(task.id)

    for task_id in task_ids:
        tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)

    history = client.get(
        "/api/v1/canvas-studio/history", params={"canvas_id": canvas["id"]}, headers=h
    ).json()["data"]["items"]
    kinds = {item["biz_type"]: item for item in history}
    assert kinds["audio"]["status"] == "succeeded"
    assert kinds["audio"]["result"]["assets"][0]["asset_type"] == "audio"
    assert kinds["llm"]["result"]["assets"][0]["asset_type"] == "text"
    assert len(kinds) == 2  # audio 两条（voice/music）+ llm 一条，按 biz_type 归并

    details = {
        item["node_id"]: item["result"]["assets"][0]["asset_type"]
        for item in history
    }
    assert details["n_voice"] == "audio"
    assert details["n_music"] == "audio"
    assert details["n_text"] == "text"
