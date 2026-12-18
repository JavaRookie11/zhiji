"""D2 多维计价公式单元测试（纯函数，不碰数据库）。"""

from __future__ import annotations

import pytest

from app.core.errors import AppError
from app.modules.credits.pricing import calc_points

SEEDANCE = {
    "quantity": "duration",
    "default_factor": 1.0,
    "factors": {
        "resolution": {"480P": 0.6, "720P": 1.0, "1080P": 1.8},
        "has_audio": {"true": 1.15, "false": 1.0},
    },
    "addons": {"reference_image_count": {"from": 1, "unit_points": 2}},
}

GPT_IMAGE = {
    "quantity": "max_images",
    "default_factor": 1.0,
    "factors": {
        "quality": {"low": 0.6, "medium": 1.0, "high": 1.6},
        "size": {"1024x1024": 1.0, "1024x1536": 1.15},
    },
    "addons": {"reference_image_count": {"from": 0, "unit_points": 4}},
}


def _calc(formula, params, unit=20, min_points=1, max_points=None):
    return calc_points(
        unit_points=unit,
        formula=formula,
        params=params,
        min_points=min_points,
        max_points=max_points,
        rounding="ceil",
    )


def test_video_base_price():
    r = _calc(SEEDANCE, {"duration": 5, "resolution": "720P", "has_audio": "false"}, unit=20, min_points=100)
    assert r.points == 100  # 20*5*1.0*1.0 = 100
    assert r.factors == {"resolution": 1.0, "has_audio": 1.0}


def test_video_with_audio_and_reference_images():
    r = _calc(
        SEEDANCE,
        {"duration": 5, "resolution": "720P", "has_audio": "true", "reference_image_count": 3},
        unit=20,
        min_points=100,
    )
    # 20*5*1.15 = 115，加项 3 张 × 2 = 6
    assert r.points == 121
    assert r.addons == {"reference_image_count": 6}


def test_addons_from_zero_and_one_are_equivalent():
    a = _calc(GPT_IMAGE, {"max_images": 1, "quality": "medium", "reference_image_count": 2}, unit=40, min_points=40)
    b = _calc(
        {**GPT_IMAGE, "addons": {"reference_image_count": {"from": 1, "unit_points": 4}}},
        {"max_images": 1, "quality": "medium", "reference_image_count": 2},
        unit=40,
        min_points=40,
    )
    assert a.points == b.points == 40 + 2 * 4


def test_missing_dimension_defaults_to_base():
    r = _calc(SEEDANCE, {"duration": 10}, unit=20, min_points=100)
    assert r.points == 200


def test_unknown_dimension_value_rejected():
    with pytest.raises(AppError) as exc:
        _calc(SEEDANCE, {"duration": 5, "resolution": "4K"}, unit=20)
    assert exc.value.code == 44002


def test_clamp_min_and_max():
    low = _calc(SEEDANCE, {"duration": 1, "resolution": "480P"}, unit=20, min_points=100)
    assert low.points == 100 and low.clamped is True
    high = _calc(SEEDANCE, {"duration": 300, "resolution": "1080P"}, unit=20, min_points=100, max_points=5000)
    assert high.points == 5000 and high.clamped is True


def test_quantity_scale():
    formula = {"quantity": "duration", "quantity_scale": 0.0166667}
    r = _calc(formula, {"duration": 60}, unit=1200)
    # 1200 × 60 × 0.0166667 = 1200.0024 → ceil → 1201
    assert r.points == 1201
