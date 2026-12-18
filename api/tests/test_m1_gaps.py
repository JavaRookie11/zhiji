"""M1 缺口修复回归：参考素材入参、上传宽高、合规 asset_id、后台 PATCH 语义、系数表一致性。"""

from __future__ import annotations

import random
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from app.core.db import session_scope
from app.core.security import hash_password
from app.models.entities import AdminUser, ModelPricing, ModelRegistry, Task
from app.modules.gateway import service as gateway
from app.modules.studio import service as studio
from app.modules.tasks import service as tasks

STATIC_MOCK = Path(__file__).resolve().parents[1] / "app" / "static" / "mock" / "image-1.png"

DIM_TO_CAP = {
    "size": "size_options",
    "quality": "quality_options",
    "resolution": "resolutions",
    "aspect_ratio": "aspect_ratios",
}


def _new_phone() -> str:
    return "137" + "".join(str(random.randint(0, 9)) for _ in range(8))


def _register(client) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": _new_phone(), "password": "Test123456", "display_name": "缺口测试"},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return {"token": data["access_token"], "user_id": data["user"]["id"]}


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _pay(client, h, points: int = 3000) -> None:
    order = client.post("/api/v1/orders/credit-pack", json={"points": points}, headers=h)
    assert order.status_code == 200, order.text
    client.post(f"/api/v1/pay/mock/{order.json()['data']['order_no']}/paid")


def _upload_image(client, h) -> dict:
    data = STATIC_MOCK.read_bytes()
    r = client.post(
        "/api/v1/image-studio/upload/image",
        headers=h,
        files={"file": ("ref.png", data, "image/png")},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _upload_audio(client, h) -> dict:
    r = client.post(
        "/api/v1/video-studio/upload/audio",
        headers=h,
        files={"file": ("ref.mp3", b"ID3\x03\x00\x00\x00fake-audio-bytes", "audio/mpeg")},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _task_params(task_no: str) -> dict:
    with session_scope() as db:
        task = db.execute(select(Task).where(Task.task_no == task_no)).scalar_one()
        return dict(task.params or {})


def _admin_token(client) -> str:
    # 测试库与开发库混用：临时口令登录后立刻把原 hash 还原，避免把本地 admin 口令改掉
    with session_scope() as db:
        admin = db.execute(select(AdminUser).where(AdminUser.username == "admin")).scalar_one()
        previous_hash = admin.password_hash
        admin.password_hash = hash_password("AdminTest@2026")
    try:
        r = client.post(
            "/api/v1/admin/auth/login", json={"username": "admin", "password": "AdminTest@2026"}
        )
        assert r.status_code == 200, r.text
        return r.json()["data"]["token"]
    finally:
        with session_scope() as db:
            admin = db.execute(select(AdminUser).where(AdminUser.username == "admin")).scalar_one()
            admin.password_hash = previous_hash


# ------------------------------------------------------------ 上传 / 合规


def test_upload_returns_dimensions_and_format(client):
    user = _register(client)
    h = _auth(user["token"])
    data = STATIC_MOCK.read_bytes()

    payload = _upload_image(client, h)
    expect = studio.image_dimensions(data)
    assert expect is not None, "测试素材应能解析出宽高"
    assert payload["width"] == expect[0]
    assert payload["height"] == expect[1]
    assert payload["format"] == "png"

    audio = _upload_audio(client, h)
    assert audio["width"] is None and audio["height"] is None
    assert audio["format"] == "mp3"


def test_compliance_echoes_asset_id(client):
    r = client.post(
        "/api/v1/video-studio/reference-assets/seedance-compliance",
        json=[
            {"asset_id": 101, "url": "a.png", "format": "png", "width": 1920, "height": 1080, "size_bytes": 2_000_000},
            {"asset_id": 102, "url": "b.png", "format": "png", "width": 100, "height": 100, "size_bytes": 10},
        ],
    )
    assert r.status_code == 200, r.text
    items = r.json()["data"]["items"]
    assert [i["asset_id"] for i in items] == [101, 102]
    assert items[0]["passed"] is True
    assert items[1]["passed"] is False


# ------------------------------------------------------------ 参考素材 / 首帧


def test_reference_assets_reach_model_params(client):
    user = _register(client)
    h = _auth(user["token"])
    _pay(client, h)
    ref = _upload_image(client, h)

    r = client.post(
        "/api/v1/image-studio/generate",
        headers=h,
        json={
            "model_key": "gpt-image-2",
            "prompt": "带参考图的生成",
            "size": "1024x1024",
            "quality": "medium",
            "max_images": 1,
            # 故意传一个错的数量，后端应以实际素材数为准
            "reference_image_count": 0,
            "reference_asset_ids": [ref["asset_id"]],
        },
    )
    assert r.status_code == 200, r.text
    params = _task_params(r.json()["data"]["task_no"])
    assert params["reference_image_count"] == 1
    assert params["reference_assets"][0]["asset_id"] == ref["asset_id"]
    assert params["reference_assets"][0]["url"] == ref["url"]

    # 别人的素材 → 404
    other = _register(client)
    oh = _auth(other["token"])
    _pay(client, oh)
    foreign = client.post(
        "/api/v1/image-studio/generate",
        headers=oh,
        json={
            "model_key": "gpt-image-2",
            "prompt": "越权参考",
            "reference_asset_ids": [ref["asset_id"]],
        },
    )
    assert foreign.status_code == 404
    assert foreign.json()["code"] == 40002

    # 类型不对（音频当参考图）→ 400
    audio = _upload_audio(client, h)
    wrong_type = client.post(
        "/api/v1/image-studio/generate",
        headers=h,
        json={
            "model_key": "gpt-image-2",
            "prompt": "类型错误",
            "reference_asset_ids": [audio["asset_id"]],
        },
    )
    assert wrong_type.status_code == 400
    assert wrong_type.json()["code"] == 40001

    # 重复素材 → 400
    dup = client.post(
        "/api/v1/image-studio/generate",
        headers=h,
        json={
            "model_key": "gpt-image-2",
            "prompt": "重复参考",
            "reference_asset_ids": [ref["asset_id"], ref["asset_id"]],
        },
    )
    assert dup.status_code == 400


def test_first_frame_is_passed_and_counted(client):
    user = _register(client)
    h = _auth(user["token"])
    _pay(client, h)
    frame = _upload_image(client, h)
    ref = _upload_image(client, h)

    r = client.post(
        "/api/v1/video-studio/generate",
        headers=h,
        json={
            "model_key": "seedance-2.5",
            "prompt": "首帧图生视频",
            "duration": 5,
            "resolution": "480P",
            "aspect_ratio": "16:9",
            "reference_asset_ids": [ref["asset_id"]],
            "first_frame_asset_id": frame["asset_id"],
        },
    )
    assert r.status_code == 200, r.text
    params = _task_params(r.json()["data"]["task_no"])
    assert params["first_frame"]["asset_id"] == frame["asset_id"]
    assert params["reference_image_count"] == 2  # 首帧也算一张参考图

    # 首帧同时出现在参考图列表 → 400
    dup = client.post(
        "/api/v1/video-studio/generate",
        headers=h,
        json={
            "model_key": "seedance-2.5",
            "prompt": "首帧重复",
            "duration": 5,
            "reference_asset_ids": [frame["asset_id"]],
            "first_frame_asset_id": frame["asset_id"],
        },
    )
    assert dup.status_code == 400


def test_gateway_rejects_first_frame_when_unsupported():
    model = SimpleNamespace(capabilities={"supports_first_frame": False, "max_reference_images": 2})
    try:
        gateway.validate_params(model, {"prompt": "x", "first_frame": {"asset_id": 1}})
    except Exception as exc:  # noqa: BLE001
        assert getattr(exc, "code", None) == 44002
    else:
        raise AssertionError("不支持首帧的模型应当被拒绝")


# ------------------------------------------------------------ 后台 PATCH 语义


def test_admin_providers_and_patch_semantics(client):
    token = _admin_token(client)
    ah = {"Authorization": f"Bearer {token}"}

    providers = client.get("/api/v1/admin/providers", headers=ah).json()["data"]
    assert providers and all("provider_key" in p for p in providers)
    provider_id = providers[0]["id"]

    model_key = f"gap-test-model-{random.randint(1000, 9999)}"
    created = client.post(
        "/api/v1/admin/models",
        headers=ah,
        json={
            "model_key": model_key,
            "provider_id": provider_id,
            "capability": "text_to_image",
            "display_name": "缺口测试模型",
            "capabilities": {"size_options": ["1024x1024"]},
        },
    )
    assert created.status_code == 200, created.text
    model_id = created.json()["data"]["id"]

    # PATCH 不再需要回传不可变字段
    patched = client.patch(
        f"/api/v1/admin/models/{model_id}", headers=ah, json={"display_name": "只改名称"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["status"] == 1

    # 不可空字段传 null → 400
    bad = client.patch(f"/api/v1/admin/models/{model_id}", headers=ah, json={"status": None})
    assert bad.status_code == 400

    # 计价：可空字段能清空，生效时间可设置
    pricing = client.post(
        "/api/v1/admin/model-pricing",
        headers=ah,
        json={
            "model_id": model_id,
            "billing_mode": "per_image",
            "unit_points": 10,
            "min_points": 10,
            "max_points": 500,
            "formula": {"quantity": "max_images", "default_factor": 1.0},
            "cost_fen": 5,
            "reason": "缺口测试建价",
        },
    )
    assert pricing.status_code == 200, pricing.text
    pricing_id = pricing.json()["data"]["id"]
    assert pricing.json()["data"]["max_points"] == 500

    cleared = client.patch(
        f"/api/v1/admin/model-pricing/{pricing_id}",
        headers=ah,
        json={"max_points": None, "effective_from": "2030-01-01T00:00:00", "reason": "清空上限"},
    )
    assert cleared.status_code == 200, cleared.text
    body = cleared.json()["data"]
    assert body["max_points"] is None
    assert body["effective_from"].startswith("2030-01-01")

    null_unit = client.patch(
        f"/api/v1/admin/model-pricing/{pricing_id}", headers=ah, json={"unit_points": None}
    )
    assert null_unit.status_code == 400

    history = client.get(f"/api/v1/admin/model-pricing/{pricing_id}/history", headers=ah).json()["data"]
    assert len(history) == 2
    assert history[0]["reason"] == "清空上限"

    # 收尾：下线测试模型，避免污染前台列表
    assert client.delete(f"/api/v1/admin/models/{model_id}", headers=ah).status_code == 200


# ------------------------------------------------------------ 系数表与能力声明一致


def test_pricing_factors_cover_declared_capabilities():
    """能力声明里的每个可选值都必须有系数，否则预估会 44002 或被静默免费。"""
    problems = []
    with session_scope() as db:
        models = list(
            db.execute(
                select(ModelRegistry).where(
                    ModelRegistry.status == 1,
                    ModelRegistry.capability.in_(["text_to_image", "text_to_video"]),
                )
            ).scalars()
        )
        for m in models:
            pricing = db.execute(
                select(ModelPricing).where(
                    ModelPricing.model_id == m.id, ModelPricing.status == 1
                )
            ).scalars().first()
            if pricing is None:
                problems.append(f"{m.model_key}: 没有生效中的计价")
                continue
            caps = m.capabilities or {}
            factors = (pricing.formula or {}).get("factors") or {}
            for dim, cap_key in DIM_TO_CAP.items():
                declared = [str(x) for x in (caps.get(cap_key) or [])]
                if not declared:
                    continue
                table = [str(k) for k in (factors.get(dim) or {}).keys()]
                missing = [x for x in declared if x not in table]
                extra = [x for x in table if x not in declared]
                if missing or extra:
                    problems.append(
                        f"{m.model_key}.{dim}: 缺 {missing} / 多 {extra}"
                    )
    assert not problems, "系数表与能力声明不一致：\n" + "\n".join(problems)


def test_declared_options_do_not_raise_44002(client):
    """逐个可选值打预估接口，确认不再有 44002。"""
    with session_scope() as db:
        models = list(
            db.execute(
                select(ModelRegistry).where(
                    ModelRegistry.status == 1,
                    ModelRegistry.capability.in_(["text_to_image", "text_to_video"]),
                )
            ).scalars()
        )
        snapshot = [(m.model_key, m.capability, dict(m.capabilities or {})) for m in models]

    for model_key, capability, caps in snapshot:
        for dim, cap_key in DIM_TO_CAP.items():
            for value in caps.get(cap_key) or []:
                endpoint = "image-points" if capability == "text_to_image" else "video-points"
                params = {"model_key": model_key, dim: value}
                if capability == "text_to_image":
                    params["max_images"] = 1
                else:
                    params["duration"] = 5
                r = client.get(f"/api/v1/credits/{endpoint}", params=params)
                assert r.status_code == 200, f"{model_key} {dim}={value} -> {r.text}"
                assert r.json()["data"]["points"] > 0


def test_generated_task_still_settles(client):
    """参考素材链路打通后，任务仍能正常结算。"""
    user = _register(client)
    h = _auth(user["token"])
    _pay(client, h)
    ref = _upload_image(client, h)

    r = client.post(
        "/api/v1/image-studio/generate",
        headers=h,
        json={
            "model_key": "gpt-image-2",
            "prompt": "参考图结算测试",
            "size": "1024x1024",
            "quality": "medium",
            "max_images": 1,
            "reference_asset_ids": [ref["asset_id"]],
        },
    )
    assert r.status_code == 200, r.text
    task_no = r.json()["data"]["task_no"]
    with session_scope() as db:
        task_id = db.execute(select(Task).where(Task.task_no == task_no)).scalar_one().id
    tasks.run_to_completion(task_id, interval=0.5, max_seconds=30)

    detail = client.get(f"/api/v1/tasks/{task_no}", headers=h).json()["data"]
    assert detail["status"] == "succeeded"
    assert detail["actual_points"] > 0
