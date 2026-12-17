"""Generate deterministic synthetic test images with known alpha ground truth.

These cover cases that are hard to score on real photos: fine hair/fur strands,
semi-transparent material, foreground/background colour similarity, complex
boundaries and multiple foreground objects.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
IMAGES = HERE / "images"
GT = HERE / "gt"


def _background(width: int, height: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    yy, xx = np.indices((height, width))
    base = np.zeros((height, width, 3), dtype=np.float32)
    # textured, cluttered background
    base[..., 0] = 120 + 55 * np.sin(xx / 23 + seed) + 30 * np.sin(yy / 17)
    base[..., 1] = 145 + 45 * np.cos(xx / 31) + 35 * np.sin((xx + yy) / 29)
    base[..., 2] = 105 + 45 * np.sin(yy / 19) + 25 * np.cos(xx / 13)
    noise = rng.normal(0, 10, size=(height, width, 3)).astype(np.float32)
    # a few geometric clutter patches
    for _ in range(18):
        x0 = int(rng.integers(0, width - 80))
        y0 = int(rng.integers(0, height - 80))
        s = int(rng.integers(30, 110))
        color = rng.uniform(50, 220, size=3)
        base[y0 : y0 + s, x0 : x0 + s] = 0.5 * base[y0 : y0 + s, x0 : x0 + s] + 0.5 * color
    return np.clip(base + noise, 0, 255).astype(np.float32)


def _supersampled_alpha(width: int, height: int, draw_fn) -> np.ndarray:
    scale = 2
    canvas = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(canvas)
    draw_fn(draw, scale)
    canvas = canvas.resize((width, height), Image.Resampling.LANCZOS)
    return np.asarray(canvas, dtype=np.float32) / 255.0


def _save(
    name: str,
    kind: str,
    rgb: np.ndarray,
    alpha: np.ndarray,
    fg: np.ndarray,
    extra: dict,
    *,
    ext: str = "png",
):
    IMAGES.mkdir(parents=True, exist_ok=True)
    GT.mkdir(parents=True, exist_ok=True)
    image_path = IMAGES / f"{name}.{ext}"
    pil = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    if ext == "jpg":
        pil.save(image_path, quality=92)
    else:
        pil.save(image_path)
    Image.fromarray(np.clip(alpha * 255, 0, 255).astype(np.uint8), "L").save(GT / f"{name}_alpha.png")
    Image.fromarray(np.clip(fg, 0, 255).astype(np.uint8), "RGB").save(GT / f"{name}_fg.png")
    entries.append(
        {
            "name": name,
            "file": f"images/{name}.{ext}",
            "kind": kind,
            "alpha": f"gt/{name}_alpha.png",
            **extra,
        }
    )


entries: list[dict] = []
W = H = 1024


def case_hair_fur():
    bg = _background(W, H, 3)

    def draw(d, s):
        # Head-like solid blob plus many thin hair/fur strands.
        d.ellipse((360 * s, 330 * s, 660 * s, 700 * s), fill=255)
        rng = np.random.default_rng(11)
        for i in range(90):
            x = 512 * s + int(rng.integers(-20, 20))
            y = 380 * s + int(rng.integers(-25, 25))
            length = int(rng.integers(120, 260)) * s
            angle = rng.uniform(-1.4, 1.4)
            x1 = x + int(np.cos(angle) * length)
            y1 = y + int(np.sin(angle) * length * 0.9)
            width = int(rng.integers(1, 4))
            d.line((x, y, x1, y1), fill=int(rng.integers(180, 255)), width=width)

    alpha = _supersampled_alpha(W, H, draw)
    alpha = np.clip(alpha, 0, 1)
    yy, xx = np.indices((H, W))
    fg = np.zeros((H, W, 3), dtype=np.float32)
    fg[..., 0] = 70 + 20 * np.sin(xx / 7)
    fg[..., 1] = 110 + 25 * np.cos(yy / 9)
    fg[..., 2] = 150 + 20 * np.sin((xx + yy) / 11)
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    _save("synthetic_hair_fur", "hair_fur", rgb, alpha, fg, {})


def case_semitransparent():
    bg = _background(W, H, 5)

    def draw(d, s):
        # translucent bubble/glass with soft rim
        d.ellipse((260 * s, 240 * s, 760 * s, 780 * s), fill=90)
        d.ellipse((360 * s, 330 * s, 660 * s, 650 * s), fill=120)
        d.ellipse((420 * s, 390 * s, 500 * s, 470 * s), fill=160)
        # second smaller transparent shape
        d.rounded_rectangle((650 * s, 620 * s, 900 * s, 880 * s), radius=40 * s, fill=80)

    alpha = _supersampled_alpha(W, H, draw)
    yy, xx = np.indices((H, W))
    fg = np.zeros((H, W, 3), dtype=np.float32)
    fg[..., 0] = 230 + 15 * np.sin(xx / 15)
    fg[..., 1] = 180 + 15 * np.cos(yy / 13)
    fg[..., 2] = 230
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    _save("synthetic_semitransparent", "semitransparent", rgb, alpha, fg, {})


def case_similar_color():
    bg = _background(W, H, 7)
    # Give the background a green cast and draw a similarly coloured object.
    bg[..., 1] = np.clip(bg[..., 1] * 0.75 + 55, 0, 255)

    def draw(d, s):
        d.ellipse((300 * s, 260 * s, 730 * s, 780 * s), fill=255)
        d.rectangle((470 * s, 490 * s, 560 * s, 800 * s), fill=255)

    alpha = _supersampled_alpha(W, H, draw)
    yy, xx = np.indices((H, W))
    fg = np.zeros((H, W, 3), dtype=np.float32)
    # close to the background's green hue
    fg[..., 0] = 80 + 10 * np.sin(xx / 9)
    fg[..., 1] = 155 + 15 * np.cos(yy / 8)
    fg[..., 2] = 65
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    _save("synthetic_similar_color", "similar_color", rgb, alpha, fg, {})


def case_multiple_objects():
    bg = _background(W, H, 9)

    def draw(d, s):
        d.ellipse((120 * s, 180 * s, 400 * s, 460 * s), fill=255)
        d.polygon([(560 * s, 160 * s), (820 * s, 260 * s), (760 * s, 500 * s), (540 * s, 420 * s)], fill=255)
        d.rounded_rectangle((200 * s, 600 * s, 520 * s, 880 * s), radius=35 * s, fill=255)
        d.ellipse((640 * s, 620 * s, 880 * s, 850 * s), fill=255)

    alpha = _supersampled_alpha(W, H, draw)
    yy, xx = np.indices((H, W))
    fg = np.zeros((H, W, 3), dtype=np.float32)
    fg[..., 0] = 200 + 20 * np.sin(xx / 10)
    fg[..., 1] = 70 + 20 * np.cos(yy / 12)
    fg[..., 2] = 55
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    _save("synthetic_multiple_objects", "multiple_objects", rgb, alpha, fg, {})


def case_complex_boundaries():
    bg = _background(W, H, 13)

    def draw(d, s):
        cx, cy = 512 * s, 512 * s
        points = []
        import math

        for i in range(72):
            r = (380 if i % 2 == 0 else 240) * s
            ang = i * math.pi / 36
            points.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(points, fill=255)
        # holes
        for hx, hy, hr in [(450, 450, 70), (600, 560, 55), (500, 640, 40)]:
            d.ellipse(
                ((hx - hr) * s, (hy - hr) * s, (hx + hr) * s, (hy + hr) * s),
                fill=0,
            )

    alpha = _supersampled_alpha(W, H, draw)
    alpha = np.asarray(
        Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)),
        dtype=np.float32,
    ) / 255.0
    yy, xx = np.indices((H, W))
    fg = np.zeros((H, W, 3), dtype=np.float32)
    fg[..., 0] = 230
    fg[..., 1] = 140 + 25 * np.sin(xx / 8)
    fg[..., 2] = 60
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    _save("synthetic_complex_boundaries", "complex_boundaries", rgb, alpha, fg, {})


def case_large_fine_details():
    width, height = 2400, 1800
    bg = _background(width, height, 17)
    scale = 2
    canvas = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(canvas)
    rng = np.random.default_rng(23)
    # large object with fine lace-like edge and many thin strands
    draw.ellipse((700 * scale, 420 * scale, 1700 * scale, 1420 * scale), fill=255)
    for i in range(180):
        angle = rng.uniform(0, 2 * math.pi)
        cx, cy = 1200 * scale, 920 * scale
        r0 = rng.uniform(300, 520) * scale
        length = rng.uniform(80, 260) * scale
        x0 = cx + math.cos(angle) * r0
        y0 = cy + math.sin(angle) * r0 * 0.72
        x1 = x0 + math.cos(angle) * length
        y1 = y0 + math.sin(angle) * length
        draw.line((x0, y0, x1, y1), fill=int(rng.integers(180, 255)), width=int(rng.integers(1, 4)))
    # fine rings / holes
    for hx, hy, hr in [(950, 780, 70), (1350, 860, 85), (1120, 1120, 50), (1480, 1150, 45)]:
        draw.ellipse(
            ((hx - hr) * scale, (hy - hr) * scale, (hx + hr) * scale, (hy + hr) * scale),
            fill=0,
        )
    alpha = np.asarray(
        canvas.resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32
    ) / 255.0
    alpha = np.clip(alpha, 0, 1)
    yy, xx = np.indices((height, width))
    fg = np.zeros((height, width, 3), dtype=np.float32)
    fg[..., 0] = 205 + 25 * np.sin(xx / 14)
    fg[..., 1] = 80 + 20 * np.cos(yy / 17)
    fg[..., 2] = 60 + 15 * np.sin((xx + yy) / 19)
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    _save("synthetic_large_fine_details", "large_fine_details", rgb, alpha, fg, {}, ext="jpg")


for fn in (
    case_hair_fur,
    case_semitransparent,
    case_similar_color,
    case_multiple_objects,
    case_complex_boundaries,
    case_large_fine_details,
):
    fn()

(HERE / "manifest.json").write_text(json.dumps({"cases": entries}, indent=2), encoding="utf-8")
print(f"Generated {len(entries)} synthetic cases in {IMAGES}")
