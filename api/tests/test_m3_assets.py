"""M3 资产库：文件夹 / 标签 / 归档 / 批量入库。"""

from __future__ import annotations

import io
import random

from PIL import Image


def _phone() -> str:
    return "138" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _user(client) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": _phone(), "password": "Test123456", "display_name": "资产库测试"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


def _upload(client, h: dict) -> int:
    img = Image.new("RGB", (64, 64), (30, 60, 120))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    r = client.post(
        "/api/v1/image-studio/upload/image",
        headers=h,
        files={"file": ("asset.png", buf.getvalue(), "image/png")},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]["asset_id"]


def test_asset_folders_tags_and_filing(client):
    h = _user(client)
    asset_id = _upload(client, h)
    asset_id2 = _upload(client, h)

    folder_a = client.post("/api/v1/canvas-studio/folders", json={"name": "短剧素材"}, headers=h).json()["data"]
    folder_b = client.post(
        "/api/v1/canvas-studio/folders", json={"name": "角色", "parent_id": folder_a["id"]}, headers=h
    ).json()["data"]
    folder_c = client.post(
        "/api/v1/canvas-studio/folders", json={"name": "三视图", "parent_id": folder_b["id"]}, headers=h
    ).json()["data"]
    assert (folder_a["level"], folder_b["level"], folder_c["level"]) == (1, 2, 3)
    assert folder_c["path"] == "/短剧素材/角色/三视图"

    too_deep = client.post(
        "/api/v1/canvas-studio/folders", json={"name": "第四级", "parent_id": folder_c["id"]}, headers=h
    )
    assert too_deep.status_code == 400

    tag = client.post("/api/v1/canvas-studio/tags", json={"name": "封面"}, headers=h).json()["data"]
    assert tag["name"] == "封面"

    patched = client.patch(
        f"/api/v1/canvas-studio/assets/{asset_id}",
        json={"folder_id": folder_c["id"], "tags": ["封面", "雪夜"]},
        headers=h,
    ).json()["data"]
    assert patched["folder_id"] == folder_c["id"]
    assert set(patched["tags"]) == {"封面", "雪夜"}

    by_folder = client.get(
        "/api/v1/canvas-studio/assets", params={"folder_id": folder_c["id"]}, headers=h
    ).json()["data"]["items"]
    assert [a["id"] for a in by_folder] == [asset_id]

    by_tag = client.get(
        "/api/v1/canvas-studio/assets", params={"tag": "封面"}, headers=h
    ).json()["data"]["items"]
    assert [a["id"] for a in by_tag] == [asset_id]

    unfiled = client.get(
        "/api/v1/canvas-studio/assets", params={"unfiled": True}, headers=h
    ).json()["data"]["items"]
    assert [a["id"] for a in unfiled] == [asset_id2]

    batch = client.post(
        "/api/v1/canvas-studio/assets/batch-save",
        json={"asset_ids": [asset_id2], "folder_id": folder_a["id"], "tags": ["批量"]},
        headers=h,
    ).json()["data"]
    assert batch[0]["folder_id"] == folder_a["id"] and batch[0]["tags"] == ["批量"]

    # 有子文件夹时不能删父级
    assert client.delete(f"/api/v1/canvas-studio/folders/{folder_b['id']}", headers=h).status_code == 400
    assert client.delete(f"/api/v1/canvas-studio/folders/{folder_c['id']}", headers=h).status_code == 200
    cleared = client.get("/api/v1/canvas-studio/assets", params={"tag": "雪夜"}, headers=h).json()["data"]["items"]
    assert cleared[0]["folder_id"] is None

    tags = client.get("/api/v1/canvas-studio/tags", headers=h).json()["data"]
    assert {t["name"] for t in tags} >= {"封面", "雪夜", "批量"}
    tag_id = next(t["id"] for t in tags if t["name"] == "封面")
    assert client.delete(f"/api/v1/canvas-studio/tags/{tag_id}", headers=h).status_code == 200
