"""Annotation model and PIL renderer for the screenshot editor.

All coordinates are in original screenshot pixels.  The editor displays a
scaled copy; save/copy always render at full resolution.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PALETTE = [
    "#e53935",  # red
    "#fb8c00",  # orange
    "#fdd835",  # yellow
    "#43a047",  # green
    "#1e88e5",  # blue
    "#8e24aa",  # purple
    "#000000",  # black
    "#ffffff",  # white
]


@dataclass
class Annotation:
    kind: str  # rect, line, arrow, pen, text, mosaic, mosaic_brush
    points: list[tuple[float, float]] = field(default_factory=list)
    color: str = PALETTE[0]
    width: int = 3
    text: str = ""
    font_size: int = 24
    style: str = ""  # mosaic fill: blur (default), pixel, solid

    def normalized(self) -> tuple[float, float, float, float]:
        xs = [p[0] for p in self.points] or [0.0]
        ys = [p[1] for p in self.points] or [0.0]
        return min(xs), min(ys), max(xs), max(ys)


def _font_path() -> str | None:
    fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for name in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf", "arial.ttf"):
        path = fonts / name
        if path.exists():
            return str(path)
    return None


def _load_font(size: int) -> ImageFont.ImageFont:
    path = _font_path()
    if path:
        try:
            return ImageFont.truetype(path, max(8, int(size)))
        except Exception:
            pass
    return ImageFont.load_default()


def _text_color(color: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    try:
        rgb = tuple(int(color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    except Exception:
        rgb = (229, 57, 53)
    luminance = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    stroke = (0, 0, 0) if luminance > 150 else (255, 255, 255)
    return rgb, stroke


def _arrow_head(
    draw: ImageDraw.ImageDraw,
    start: tuple[float, float],
    end: tuple[float, float],
    color: str,
    width: int,
) -> None:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length < 2:
        return
    ux, uy = dx / length, dy / length
    head = max(12.0, width * 4.5)
    angle = math.radians(28)
    for sign in (-1, 1):
        hx = end[0] - head * (ux * math.cos(angle) - sign * uy * math.sin(angle))
        hy = end[1] - head * (uy * math.cos(angle) + sign * ux * math.sin(angle))
        draw.line((end, (hx, hy)), fill=color, width=width)


def _hex_rgb(color: str, default: tuple[int, int, int] = (0, 0, 0)) -> tuple[int, int, int]:
    try:
        value = color.strip().lstrip("#")
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except Exception:
        return default


def _blurred_region(region: Image.Image) -> Image.Image:
    """Smooth frosted blur that reads as "obscured" rather than blocky tiles."""
    w, h = region.size
    if w < 2 or h < 2:
        return region.copy()
    factor = max(6, min(18, int(round(min(w, h) * 0.35))))
    small = region.resize(
        (max(1, w // factor), max(1, h // factor)),
        Image.Resampling.BOX,
    )
    out = small.resize(region.size, Image.Resampling.BICUBIC)
    radius = max(3.0, min(20.0, min(w, h) * 0.09))
    return out.filter(ImageFilter.GaussianBlur(radius))


def _pixelated_region(region: Image.Image) -> Image.Image:
    """Classic square mosaic with evenly averaged blocks."""
    w, h = region.size
    if w < 2 or h < 2:
        return region.copy()
    block = max(8, min(18, int(round(min(w, h) / 4))))
    cols = max(1, w // block)
    rows = max(1, h // block)
    small = region.resize((cols, rows), Image.Resampling.BOX)
    return small.resize(region.size, Image.Resampling.NEAREST)


def _clamp_box(
    image: Image.Image, box: tuple[float, float, float, float]
) -> tuple[int, int, int, int] | None:
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(image.width, x1), min(image.height, y1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return x0, y0, x1, y1


def _obscure(image: Image.Image, box: tuple[float, float, float, float]) -> None:
    bounds = _clamp_box(image, box)
    if bounds is None:
        return
    x0, y0, x1, y1 = bounds
    region = image.crop(bounds)
    image.paste(_blurred_region(region), (x0, y0))


def _pixelate(image: Image.Image, box: tuple[float, float, float, float]) -> None:
    bounds = _clamp_box(image, box)
    if bounds is None:
        return
    x0, y0, x1, y1 = bounds
    region = image.crop(bounds)
    image.paste(_pixelated_region(region), (x0, y0))


def _solid(
    image: Image.Image,
    box: tuple[float, float, float, float],
    color: str,
) -> None:
    bounds = _clamp_box(image, box)
    if bounds is None:
        return
    image.paste(_hex_rgb(color), bounds)


def _brush_mask(
    size: tuple[int, int], ann: Annotation
) -> Image.Image | None:
    points = [(int(round(x)), int(round(y))) for x, y in ann.points]
    if not points:
        return None
    radius = max(6, int(ann.width))
    mask = Image.new("L", size, 0)
    mdraw = ImageDraw.Draw(mask)
    if len(points) == 1:
        x, y = points[0]
        mdraw.ellipse(
            (x - radius // 2, y - radius // 2, x + radius // 2, y + radius // 2),
            fill=255,
        )
    else:
        mdraw.line(points, fill=255, width=radius, joint="curve")
        cap = max(1, radius // 2)
        for x, y in (points[0], points[-1]):
            mdraw.ellipse((x - cap, y - cap, x + cap, y + cap), fill=255)
    return mask


def _obscure_brush(image: Image.Image, ann: Annotation) -> None:
    """Soften a round brush stroke (the WeChat-style mosaic tool)."""
    mask = _brush_mask(image.size, ann)
    if mask is None:
        return
    bbox = mask.getbbox()
    if bbox is None:
        return
    radius = max(6, int(ann.width))
    pad = max(8, radius)
    ex0 = max(0, bbox[0] - pad)
    ey0 = max(0, bbox[1] - pad)
    ex1 = min(image.width, bbox[2] + pad)
    ey1 = min(image.height, bbox[3] + pad)
    if ex1 - ex0 < 2 or ey1 - ey0 < 2:
        return
    region = image.crop((ex0, ey0, ex1, ey1))
    blurred = _blurred_region(region)
    mask_crop = mask.crop((ex0, ey0, ex1, ey1)).filter(
        ImageFilter.GaussianBlur(1.2)
    )
    image.paste(
        Image.composite(blurred, region, mask_crop),
        (ex0, ey0),
    )


def _pixelate_brush(image: Image.Image, ann: Annotation) -> None:
    mask = _brush_mask(image.size, ann)
    if mask is None:
        return
    bbox = mask.getbbox()
    if bbox is None:
        return
    region = image.crop(bbox)
    pixelated = _pixelated_region(region)
    image.paste(
        Image.composite(pixelated, region, mask.crop(bbox)),
        (bbox[0], bbox[1]),
    )


def _solid_brush(image: Image.Image, ann: Annotation) -> None:
    mask = _brush_mask(image.size, ann)
    if mask is None:
        return
    bbox = mask.getbbox()
    if bbox is None:
        return
    image.paste(_hex_rgb(ann.color), bbox, mask.crop(bbox))


def annotation_bbox(ann: Annotation) -> tuple[float, float, float, float]:
    """Bounding box of an annotation in image pixels (stroke included)."""
    kind = ann.kind
    if kind == "text":
        if not ann.points:
            return (0.0, 0.0, 0.0, 0.0)
        x, y = ann.points[0]
        font = _load_font(ann.font_size)
        try:
            draw = ImageDraw.Draw(Image.new("L", (1, 1)))
            box = draw.multiline_textbbox(
                (x, y),
                ann.text or " ",
                font=font,
                spacing=max(2, ann.font_size // 6),
                stroke_width=max(1, ann.font_size // 14),
            )
        except Exception:
            box = (
                x,
                y,
                x + ann.font_size * max(1, len(ann.text)),
                y + ann.font_size,
            )
        return tuple(float(v) for v in box)  # type: ignore[return-value]
    if kind in ("line", "arrow") and len(ann.points) >= 2:
        (x0, y0), (x1, y1) = ann.points[0], ann.points[-1]
        if kind == "line":
            y1 = y0
        pad = max(4.0, ann.width * 2.0)
        return (min(x0, x1) - pad, min(y0, y1) - pad, max(x0, x1) + pad, max(y0, y1) + pad)
    x0, y0, x1, y1 = ann.normalized()
    pad = 0.0
    if kind == "mosaic_brush":
        pad = max(3.0, ann.width / 2.0)
    elif kind == "pen":
        pad = max(2.0, ann.width / 2.0)
    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def render_annotations(
    base: Image.Image,
    annotations: list[Annotation],
    origin: tuple[int, int] = (0, 0),
) -> Image.Image:
    """Render annotations in order onto a copy of the screenshot.

    ``origin`` is subtracted from every point, so a crop of the full screenshot
    can share the same annotation list as the full-screen preview.
    """
    image = base.convert("RGB").copy()
    ox, oy = int(origin[0]), int(origin[1])
    if ox or oy:
        annotations = [
            replace(
                ann,
                points=[(x - ox, y - oy) for x, y in ann.points],
            )
            for ann in annotations
        ]
    draw = ImageDraw.Draw(image)
    for ann in annotations:
        kind = ann.kind
        if kind == "mosaic":
            style = (ann.style or "blur").lower()
            if style == "pixel":
                _pixelate(image, ann.normalized())
            elif style == "solid":
                _solid(image, ann.normalized(), ann.color)
            else:
                _obscure(image, ann.normalized())
            continue
        if kind == "mosaic_brush":
            style = (ann.style or "blur").lower()
            if style == "pixel":
                _pixelate_brush(image, ann)
            elif style == "solid":
                _solid_brush(image, ann)
            else:
                _obscure_brush(image, ann)
            continue
        if kind == "rect":
            draw.rectangle(
                ann.normalized(), outline=ann.color, width=max(1, int(ann.width))
            )
        elif kind == "line":
            if len(ann.points) >= 2:
                start, end = ann.points[0], ann.points[-1]
                draw.line(
                    (start[0], start[1], end[0], start[1]),
                    fill=ann.color,
                    width=max(1, int(ann.width)),
                )
        elif kind == "arrow":
            if len(ann.points) >= 2:
                start, end = ann.points[0], ann.points[-1]
                draw.line((start, end), fill=ann.color, width=max(1, int(ann.width)))
                _arrow_head(draw, start, end, ann.color, max(1, int(ann.width)))
        elif kind == "pen":
            if len(ann.points) >= 2:
                draw.line(
                    [(int(x), int(y)) for x, y in ann.points],
                    fill=ann.color,
                    width=max(1, int(ann.width)),
                    joint="curve",
                )
            elif ann.points:
                x, y = ann.points[0]
                r = max(1, ann.width // 2)
                draw.ellipse((x - r, y - r, x + r, y + r), fill=ann.color)
        elif kind == "text":
            if not ann.text.strip() or not ann.points:
                continue
            x, y = ann.points[0]
            font = _load_font(ann.font_size)
            rgb, stroke = _text_color(ann.color)
            draw.multiline_text(
                (x, y),
                ann.text,
                font=font,
                fill=rgb,
                stroke_width=max(1, ann.font_size // 14),
                stroke_fill=stroke,
                spacing=max(2, ann.font_size // 6),
            )
    return image
