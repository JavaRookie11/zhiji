"""画布图像处理工具集（M3）。

本文件的实现是「本地真实处理」：裁剪 / 宫格 / 标注 / 放大 / 扩图 / 抠图 / 擦除 / 重绘 / 全景
都用 Pillow 直接改图，不消耗积分、不经过模型网关；产出写入静态目录并登记为 derived 素材。

重绘 / 擦除 / 抠图属于「能用但不精」的本地演示版本，真正的 AI 重绘/抠图仍要接模型。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import not_found, param_error
from app.models.entities import Asset, User

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"
DERIVED_ROOT = STATIC_DIR / "uploads" / "derived"
MAX_INPUT_BYTES = 40 * 1024 * 1024
MAX_SIDE = 8192

ASPECTS: dict[str, float] = {
    "1:1": 1.0,
    "16:9": 16 / 9,
    "9:16": 9 / 16,
    "4:3": 4 / 3,
    "3:4": 3 / 4,
}

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\arial.ttf",
)


def _font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _get_image_asset(db: Session, user: User, asset_id: int) -> Asset:
    asset = db.execute(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.user_id == user.id,
            Asset.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if asset is None:
        raise not_found("素材不存在")
    if asset.asset_type != "image":
        raise param_error("只能处理图片素材")
    return asset


def _local_path(url: str) -> Path:
    if not url.startswith("/static/"):
        raise param_error("素材不是本地文件，暂不支持处理")
    path = (STATIC_DIR / url[len("/static/") :]).resolve()
    if not str(path).startswith(str(STATIC_DIR.resolve())):
        raise param_error("素材路径非法")
    if not path.exists():
        raise param_error("素材文件不存在")
    return path


def _load_image(asset: Asset) -> Image.Image:
    path = _local_path(asset.url)
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise param_error("图片过大（>40MB），暂不支持处理")
    img = Image.open(path)
    img.load()
    if img.width > 12000 or img.height > 12000:
        raise param_error("图片尺寸过大（>12000px）")
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    return img


def _save(
    db: Session,
    user: User,
    image: Image.Image,
    *,
    name: str,
    source: Asset,
    prompt: str | None = None,
) -> Asset:
    now = datetime.now()
    day = now.strftime("%Y%m%d")
    folder = DERIVED_ROOT / day
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.png"
    path = folder / filename
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA")
    image.save(path, format="PNG", optimize=True)
    url = f"/static/uploads/derived/{day}/{filename}"
    asset = Asset(
        space_id=0,
        user_id=user.id,
        source="derived",
        asset_type="image",
        name=name[:128],
        url=url,
        thumbnail_url=url,
        width=image.width,
        height=image.height,
        size_bytes=path.stat().st_size,
        prompt=prompt,
        params={"source_asset_id": source.id},
        created_at=now,
        updated_at=now,
    )
    db.add(asset)
    db.flush()
    return asset


def asset_to_dict(asset: Asset) -> dict[str, Any]:
    return {
        "id": asset.id,
        "asset_type": asset.asset_type,
        "source": asset.source,
        "name": asset.name,
        "url": asset.url,
        "thumbnail_url": asset.thumbnail_url,
        "width": asset.width,
        "height": asset.height,
        "size_bytes": asset.size_bytes,
    }


# ---------------------------------------------------------------- 操作实现


def _crop(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    aspect = str(params.get("aspect") or "1:1")
    if aspect == "custom":
        target = float(params.get("width") or img.width) / float(params.get("height") or img.height)
    elif aspect in ASPECTS:
        target = ASPECTS[aspect]
    else:
        raise param_error(f"不支持的裁剪比例：{aspect}")
    w, h = img.size
    if w / h > target:  # 太宽 → 左右裁
        new_w = int(round(h * target))
        left = int((w - new_w) * float(params.get("x", 0.5)))
        box = (left, 0, left + new_w, h)
    else:
        new_h = int(round(w / target))
        top = int((h - new_h) * float(params.get("y", 0.5)))
        box = (0, top, w, top + new_h)
    return [img.crop(box)]


def _grid(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    rows = int(params.get("rows") or 3)
    cols = int(params.get("cols") or 3)
    if not (1 <= rows <= 10 and 1 <= cols <= 10):
        raise param_error("宫格行列数需在 1–10 之间")
    if rows * cols > 36:
        raise param_error("宫格数量过多")
    w, h = img.size
    tw, th = w // cols, h // rows
    out = []
    for r in range(rows):
        for c in range(cols):
            left = c * tw
            top = r * th
            right = w if c == cols - 1 else left + tw
            bottom = h if r == rows - 1 else top + th
            out.append(img.crop((left, top, right, bottom)))
    return out


def _annotate(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    text = str(params.get("text") or "标注")
    out = img.copy()
    draw = ImageDraw.Draw(out, "RGBA")
    size = int(params.get("font_size") or max(18, round(img.width * 0.045)))
    font = _font(size)
    x = int(img.width * float(params.get("x", 0.04)))
    y = int(img.height * float(params.get("y", 0.82)))
    color = str(params.get("color") or "#ffffff")
    stroke = str(params.get("stroke") or "#000000")
    draw.text((x, y), text[:200], font=font, fill=color, stroke_width=max(1, size // 16), stroke_fill=stroke)
    for box in params.get("rects") or []:
        left = int(float(box.get("x", 0)) * img.width)
        top = int(float(box.get("y", 0)) * img.height)
        right = left + int(float(box.get("w", 0.2)) * img.width)
        bottom = top + int(float(box.get("h", 0.2)) * img.height)
        draw.rectangle((left, top, right, bottom), outline=color, width=max(2, size // 12))
    return [out]


def _upscale(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    scale = int(params.get("scale") or 2)
    if scale not in (2, 4):
        raise param_error("放大倍数只支持 2x / 4x")
    w, h = img.width * scale, img.height * scale
    if max(w, h) > MAX_SIDE:
        ratio = MAX_SIDE / max(w, h)
        w, h = int(w * ratio), int(h * ratio)
    return [img.resize((max(1, w), max(1, h)), Image.LANCZOS)]


def _outpaint(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    ratio = str(params.get("aspect") or "16:9")
    if ratio not in ASPECTS:
        raise param_error(f"不支持的扩图比例：{ratio}")
    target = ASPECTS[ratio]
    w, h = img.size
    if w / h > target:
        new_w, new_h = w, int(round(w / target))
    else:
        new_h, new_w = h, int(round(h * target))
    if max(new_w, new_h) > MAX_SIDE:
        k = MAX_SIDE / max(new_w, new_h)
        new_w, new_h = int(new_w * k), int(new_h * k)
    canvas = Image.new("RGBA", (new_w, new_h))
    # 用模糊拉满的原图铺底，再把原图居中贴回，形成扩图感
    cover = img.resize((new_w, new_h), Image.LANCZOS).filter(ImageFilter.GaussianBlur(28))
    canvas.paste(cover, (0, 0))
    ox, oy = (new_w - w) // 2, (new_h - h) // 2
    canvas.paste(img, (ox, oy), img if img.mode == "RGBA" else None)
    return [canvas]


def _matting(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    tolerance = int(params.get("tolerance") or 36)
    rgba = img.convert("RGBA")
    w, h = rgba.size
    samples = [
        rgba.getpixel((0, 0)),
        rgba.getpixel((w - 1, 0)),
        rgba.getpixel((0, h - 1)),
        rgba.getpixel((w - 1, h - 1)),
    ]
    br = sum(p[0] for p in samples) // 4
    bg = sum(p[1] for p in samples) // 4
    bb = sum(p[2] for p in samples) // 4
    pixels = rgba.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            if abs(r - br) + abs(g - bg) + abs(b - bb) <= tolerance * 3:
                pixels[x, y] = (r, g, b, 0)
    return [rgba]


def _region(img: Image.Image, params: dict[str, Any]) -> tuple[int, int, int, int]:
    x = int(float(params.get("x", 0.25)) * img.width)
    y = int(float(params.get("y", 0.25)) * img.height)
    w = int(float(params.get("w", 0.5)) * img.width)
    h = int(float(params.get("h", 0.5)) * img.height)
    x = max(0, min(img.width - 1, x))
    y = max(0, min(img.height - 1, y))
    w = max(1, min(img.width - x, w))
    h = max(1, min(img.height - y, h))
    return x, y, w, h


def _erase(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    x, y, w, h = _region(img, params)
    out = img.copy()
    region = out.crop((x, y, x + w, y + h)).filter(ImageFilter.GaussianBlur(18))
    out.paste(region, (x, y))
    return [out]


def _redraw(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    x, y, w, h = _region(img, params)
    out = img.copy()
    region = out.crop((x, y, x + w, y + h)).filter(ImageFilter.GaussianBlur(10))
    out.paste(region, (x, y))
    prompt = str(params.get("prompt") or "重绘")[:80]
    draw = ImageDraw.Draw(out, "RGBA")
    font = _font(max(14, round(img.width * 0.025)))
    draw.rectangle((x, y, x + w, y + h), outline="#5b6cff", width=3)
    draw.text((x + 8, y + 8), prompt, font=font, fill="#ffffff", stroke_width=2, stroke_fill="#000000")
    return [out]


def _panorama(img: Image.Image, params: dict[str, Any]) -> list[Image.Image]:
    target_w = int(params.get("width") or max(2048, img.width * 2))
    target_w = min(target_w, 6144)
    target_h = target_w // 2
    scale = target_h / img.height
    tile_w = max(1, int(img.width * scale))
    base = img.resize((tile_w, target_h), Image.LANCZOS)
    flipped = base.transpose(Image.FLIP_LEFT_RIGHT)
    canvas = Image.new("RGBA", (target_w, target_h))
    x = 0
    flip = False
    while x < target_w:
        tile = flipped if flip else base
        canvas.paste(tile, (x, 0))
        x += tile_w
        flip = not flip
    return [canvas]


OPERATIONS: dict[str, Any] = {
    "crop": _crop,
    "grid": _grid,
    "annotate": _annotate,
    "upscale": _upscale,
    "outpaint": _outpaint,
    "matting": _matting,
    "erase": _erase,
    "redraw": _redraw,
    "panorama": _panorama,
}

OPERATION_LABELS = {
    "crop": "裁剪",
    "grid": "宫格切分",
    "annotate": "标注",
    "upscale": "高清放大",
    "outpaint": "扩图",
    "matting": "抠图",
    "erase": "擦除",
    "redraw": "重绘",
    "panorama": "720 全景",
}


def process(
    db: Session,
    user: User,
    *,
    asset_id: int,
    operation: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if operation not in OPERATIONS:
        raise param_error(f"不支持的图像处理：{operation}")
    source = _get_image_asset(db, user, asset_id)
    img = _load_image(source)
    try:
        results = OPERATIONS[operation](img, params or {})
    except MemoryError as exc:  # noqa: BLE001
        raise param_error("图片过大，处理失败") from exc
    assets = []
    for idx, out_img in enumerate(results, start=1):
        suffix = f" {idx}" if len(results) > 1 else ""
        asset = _save(
            db,
            user,
            out_img,
            name=f"{OPERATION_LABELS[operation]} · {source.name or source.id}{suffix}",
            source=source,
            prompt=(params or {}).get("prompt"),
        )
        assets.append(asset_to_dict(asset))
    db.commit()
    return {"operation": operation, "assets": assets}
