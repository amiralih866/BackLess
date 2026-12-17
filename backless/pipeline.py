"""Image processing pipeline for background removal.

The pipeline owns format-independent work: safe decoding, alpha upsampling,
optional edge-aware refinement, alpha matting, decontamination, tiled
high-resolution inference and RGBA assembly. Model-specific work lives behind
``ModelService`` so any registered model can be used interchangeably.
"""

from __future__ import annotations

import logging
import time
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import Settings, get_settings
from .errors import ImageDecodeError, ImageTooLargeError
from .registry import get_spec
from .runtime import ModelService

logger = logging.getLogger(__name__)


@dataclass
class PipelineOptions:
    """Per-request overrides; ``None`` means use settings defaults."""

    edge_refine: str | None = None
    matting: bool | None = None
    decontaminate: str | None = None
    high_res: str | None = None
    high_res_min_pixels: int | None = None
    high_res_tile_size: int | None = None
    high_res_overlap: int | None = None
    high_res_max_tiles: int | None = None

    def resolved(self, settings: Settings) -> "PipelineOptions":
        return PipelineOptions(
            edge_refine=self.edge_refine or settings.edge_refine,
            matting=settings.matting if self.matting is None else self.matting,
            decontaminate=self.decontaminate or settings.decontaminate,
            high_res=self.high_res or settings.high_res,
            high_res_min_pixels=(
                self.high_res_min_pixels
                if self.high_res_min_pixels is not None
                else settings.high_res_min_pixels
            ),
            high_res_tile_size=(
                self.high_res_tile_size or settings.high_res_tile_size
            ),
            high_res_overlap=(
                self.high_res_overlap
                if self.high_res_overlap is not None
                else settings.high_res_overlap
            ),
            high_res_max_tiles=(
                self.high_res_max_tiles or settings.high_res_max_tiles
            ),
        )


@dataclass
class PipelineResult:
    image: Image.Image
    metadata: dict[str, Any]


def load_image(path: str | Path, settings: Settings | None = None) -> Image.Image:
    """Open and decode an image safely, honouring EXIF orientation."""
    settings = settings or get_settings()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as opened:
                width, height = opened.size
                if width <= 0 or height <= 0:
                    raise ImageDecodeError("ابعاد تصویر نامعتبر است.")
                if width * height > settings.max_image_pixels:
                    raise ImageTooLargeError(
                        f"تصویر بزرگ‌تر از حد مجاز است "
                        f"({width * height:,} > {settings.max_image_pixels:,} پیکسل)."
                    )
                image = ImageOps.exif_transpose(opened)
                image.load()
                return image
    except ImageTooLargeError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageTooLargeError("تصویر برای پردازش بیش از حد بزرگ است.") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageDecodeError("فایل تصویر قابل خواندن نیست.") from exc


def _split_alpha(image: Image.Image) -> tuple[Image.Image, np.ndarray | None]:
    """Return an RGB image for inference and the original alpha if present."""
    has_alpha = image.mode in ("RGBA", "LA", "PA") or (
        image.mode == "P" and "transparency" in image.info
    )
    if not has_alpha:
        return image.convert("RGB"), None
    rgba = image.convert("RGBA")
    alpha = np.asarray(rgba.getchannel("A"), dtype=np.float32) / 255.0
    if float(alpha.min()) >= 0.999:
        return rgba.convert("RGB"), None
    # Transparent source pixels often carry arbitrary RGB; composite on white
    # so the segmentation model sees a sensible image.
    bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    rgb = Image.alpha_composite(bg, rgba).convert("RGB")
    return rgb, alpha


def _resize_alpha(alpha: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """High-quality float alpha resize; accepts (H, W) float32."""
    if alpha.shape == (size[1], size[0]):
        return np.clip(alpha.astype(np.float32, copy=False), 0.0, 1.0)
    alpha_img = Image.fromarray(np.ascontiguousarray(alpha, dtype=np.float32), mode="F")
    resized = alpha_img.resize(size, Image.Resampling.LANCZOS)
    out = np.asarray(resized, dtype=np.float32)
    return np.clip(out, 0.0, 1.0)


def guided_refine_alpha(
    rgb: np.ndarray, alpha: np.ndarray, radius: int, eps: float = 1e-4
) -> np.ndarray:
    """Fast guided filter: snap an upsampled mask to native image edges."""
    from scipy.ndimage import uniform_filter

    if radius < 1:
        return alpha
    guide = (
        0.299 * rgb[..., 0].astype(np.float32)
        + 0.587 * rgb[..., 1].astype(np.float32)
        + 0.114 * rgb[..., 2].astype(np.float32)
    ) / 255.0
    p = alpha.astype(np.float32, copy=False)
    size = 2 * radius + 1
    mean_i = uniform_filter(guide, size=size, mode="reflect")
    mean_p = uniform_filter(p, size=size, mode="reflect")
    corr_i = uniform_filter(guide * guide, size=size, mode="reflect")
    corr_ip = uniform_filter(guide * p, size=size, mode="reflect")
    var_i = corr_i - mean_i * mean_i
    cov_ip = corr_ip - mean_i * mean_p
    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i
    mean_a = uniform_filter(a, size=size, mode="reflect")
    mean_b = uniform_filter(b, size=size, mode="reflect")
    refined = np.clip(mean_a * guide + mean_b, 0.0, 1.0)
    # Keep fully opaque/transparent interiors untouched; refine only the band.
    band = (p > 0.002) & (p < 0.998)
    out = p.copy()
    out[band] = refined[band]
    return out


def pymatting_refine_alpha(
    rgb_u8: np.ndarray, alpha: np.ndarray, low: float = 0.02, high: float = 0.98
) -> np.ndarray:
    """Closed-form alpha matting on the uncertain band (optional, slow)."""
    try:
        from pymatting import estimate_alpha_cf
    except ImportError:  # pragma: no cover - optional at runtime
        logger.warning("pymatting is not installed; skipping alpha matting")
        return alpha
    trimap = np.full(alpha.shape, 0.5, dtype=np.float64)
    trimap[alpha >= high] = 1.0
    trimap[alpha <= low] = 0.0
    if np.all(trimap == 0.0) or np.all(trimap == 1.0) or not np.any(trimap == 0.5):
        return alpha
    image = rgb_u8.astype(np.float64) / 255.0
    refined = estimate_alpha_cf(image, trimap)
    return np.clip(refined.astype(np.float32), 0.0, 1.0)


def decontaminate_rgb_fast(
    rgb_u8: np.ndarray, alpha: np.ndarray, sigma: float = 1.5
) -> np.ndarray:
    """Remove old-background colour from semi-transparent edge pixels.

    Estimates foreground colour by alpha-weighted diffusion from nearby opaque
    foreground pixels and bleeds that colour into fringe/transparent pixels.
    """
    from scipy.ndimage import gaussian_filter

    rgb = rgb_u8.astype(np.float32) / 255.0
    weights = np.clip(alpha, 0.0, 1.0) ** 2
    den = gaussian_filter(weights, sigma=sigma, mode="nearest")
    fg = np.empty_like(rgb)
    for channel in range(3):
        num = gaussian_filter(rgb[..., channel] * weights, sigma=sigma, mode="nearest")
        fg[..., channel] = num / np.maximum(den, 1e-5)
    out = rgb.copy()
    edge = (alpha > 0.004) & (alpha < 0.98)
    out[edge] = fg[edge]
    # Fill fully transparent pixels near the foreground too; this prevents
    # bright/dark halos when downstream renderers resample the PNG.
    clear = alpha <= 0.004
    usable = clear & (den > 0.01)
    out[usable] = fg[usable]
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


def decontaminate_rgb_ml(rgb_u8: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Multi-level foreground estimation from pymatting.

    Recovers the true foreground colour from C = a*F + (1-a)*B on edge pixels
    so old-background colour does not create a fringe on a new background.
    """
    try:
        from pymatting import estimate_foreground_ml
    except ImportError:  # pragma: no cover
        return decontaminate_rgb_fast(rgb_u8, alpha)
    image = rgb_u8.astype(np.float64) / 255.0
    foreground = estimate_foreground_ml(image, alpha.astype(np.float64))
    out = np.clip(foreground * 255.0 + 0.5, 0, 255).astype(np.uint8)
    # Keep opaque pixels byte-identical to the source image.
    opaque = alpha >= 0.995
    if bool(opaque.any()):
        out[opaque] = rgb_u8[opaque]
    return out


def _tile_starts(length: int, tile: int, stride: int) -> list[int]:
    if length <= tile:
        return [0]
    starts: list[int] = []
    pos = 0
    while pos + tile < length:
        starts.append(pos)
        pos += stride
    starts.append(max(0, length - tile))
    return sorted(set(starts))


def tiled_infer_alpha(
    service: ModelService,
    model_key: str,
    rgb: Image.Image,
    base_alpha: np.ndarray,
    *,
    tile_size: int,
    overlap: int,
    max_tiles: int,
) -> tuple[np.ndarray, dict]:
    """High-resolution inference over overlapping native-resolution tiles.

    The full-image mask supplies semantic context/support; tiles refine detail
    where the base mask indicates foreground. Background-only tiles are skipped.
    """
    width, height = rgb.size
    stride = max(64, tile_size - overlap)
    xs = _tile_starts(width, tile_size, stride)
    ys = _tile_starts(height, tile_size, stride)
    total_tiles = len(xs) * len(ys)
    meta = {"tiles_total": total_tiles, "tiles_run": 0, "tiles_skipped": 0}
    if total_tiles > max_tiles:
        logger.warning(
            "Skipping tiled inference: %s tiles exceeds limit %s", total_tiles, max_tiles
        )
        meta["tiles_skipped_reason"] = "max_tiles_exceeded"
        return base_alpha, meta

    from scipy.ndimage import binary_dilation, gaussian_filter

    accum = np.zeros((height, width), dtype=np.float32)
    weights = np.zeros((height, width), dtype=np.float32)
    hann_y = np.hanning(tile_size).astype(np.float32) + 1e-3
    hann_x = np.hanning(tile_size).astype(np.float32) + 1e-3
    window = np.outer(hann_y, hann_x)

    support = base_alpha > 0.008
    if support.any():
        support = binary_dilation(support, iterations=2)
    support_soft = gaussian_filter(support.astype(np.float32), sigma=1.5)

    for y0 in ys:
        for x0 in xs:
            x1 = min(width, x0 + tile_size)
            y1 = min(height, y0 + tile_size)
            tw, th = x1 - x0, y1 - y0
            tile_support = support[y0:y1, x0:x1]
            if not bool(tile_support.any()):
                meta["tiles_skipped"] += 1
                continue
            crop = rgb.crop((x0, y0, x1, y1))
            alpha_tile = service.predict(model_key, crop)
            alpha_tile = _resize_alpha(alpha_tile, (tw, th))
            w = window[:th, :tw]
            accum[y0:y1, x0:x1] += alpha_tile * w
            weights[y0:y1, x0:x1] += w
            meta["tiles_run"] += 1

    covered = weights > 1e-4
    if not bool(covered.any()):
        return base_alpha, meta
    tile_alpha = np.zeros_like(base_alpha)
    tile_alpha[covered] = accum[covered] / weights[covered]

    mask = covered & (support_soft > 0.02)
    combined = base_alpha.copy()
    combined[mask] = tile_alpha[mask]
    return np.clip(combined, 0.0, 1.0), meta


def run_pipeline(
    image: Image.Image,
    model_key: str,
    *,
    service: ModelService,
    settings: Settings | None = None,
    options: PipelineOptions | None = None,
) -> PipelineResult:
    settings = settings or service.settings or get_settings()
    opts = (options or PipelineOptions()).resolved(settings)
    started = time.perf_counter()
    timings: dict[str, float] = {}

    width, height = image.size
    if width <= 0 or height <= 0:
        raise ImageDecodeError("ابعاد تصویر نامعتبر است.")
    if width * height > settings.max_image_pixels:
        raise ImageTooLargeError(
            f"تصویر بزرگ‌تر از حد مجاز است "
            f"({width * height:,} > {settings.max_image_pixels:,} پیکسل)."
        )

    rgb, original_alpha = _split_alpha(image)
    rgb_u8 = np.asarray(rgb, dtype=np.uint8)

    # 1) Base inference
    t0 = time.perf_counter()
    alpha_small = service.predict(model_key, rgb)
    timings["infer_base"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    alpha = _resize_alpha(alpha_small, (width, height))
    timings["alpha_resize"] = time.perf_counter() - t0

    spec = get_spec(model_key)
    input_size = spec.input_size
    scale = max(width, height) / max(1, input_size)

    # 2) Optional tiled high-resolution inference
    tile_meta: dict[str, Any] = {}
    use_tiles = opts.high_res == "on" or (
        opts.high_res == "auto" and width * height >= opts.high_res_min_pixels
    )
    if use_tiles:
        t0 = time.perf_counter()
        alpha, tile_meta = tiled_infer_alpha(
            service,
            model_key,
            rgb,
            alpha,
            tile_size=opts.high_res_tile_size,
            overlap=opts.high_res_overlap,
            max_tiles=opts.high_res_max_tiles,
        )
        timings["infer_tiles"] = time.perf_counter() - t0

    # 3) Edge-aware mask refinement using native-resolution image edges.
    refine_mode = opts.edge_refine
    do_refine = refine_mode == "on" or (
        refine_mode == "auto" and scale > 1.05 and width * height <= 25_000_000
    )
    if do_refine:
        t0 = time.perf_counter()
        radius = int(max(2, min(4, round(scale))))
        alpha = guided_refine_alpha(rgb_u8, alpha, radius=radius)
        timings["edge_refine"] = time.perf_counter() - t0

    # 4) Optional alpha matting on the uncertain band.
    if opts.matting:
        t0 = time.perf_counter()
        alpha = pymatting_refine_alpha(rgb_u8, alpha)
        timings["matting"] = time.perf_counter() - t0

    # 5) Fold in existing transparency so we never make transparent pixels opaque.
    if original_alpha is not None:
        alpha = np.clip(alpha * original_alpha, 0.0, 1.0)

    # 6) Optional foreground colour decontamination (halo/fringe removal).
    out_rgb = rgb_u8
    decontam_mode = opts.decontaminate
    has_semitransparent = bool(((alpha > 0.01) & (alpha < 0.98)).any())
    do_decontaminate = decontam_mode == "on" or (
        decontam_mode == "auto" and has_semitransparent and width * height <= 25_000_000
    )
    if do_decontaminate:
        t0 = time.perf_counter()
        out_rgb = decontaminate_rgb_ml(rgb_u8, alpha)
        timings["decontaminate"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    alpha_u8 = np.clip(np.rint(alpha * 255.0), 0, 255).astype(np.uint8)
    rgba = np.dstack([out_rgb, alpha_u8])
    result = Image.fromarray(rgba, mode="RGBA")
    timings["assemble"] = time.perf_counter() - t0
    timings["total"] = time.perf_counter() - started

    metadata = {
        "model": model_key,
        "width": width,
        "height": height,
        "options": {
            "edge_refine": opts.edge_refine,
            "edge_refine_applied": do_refine,
            "matting": opts.matting,
            "decontaminate": opts.decontaminate,
            "decontaminate_applied": do_decontaminate,
            "high_res": opts.high_res,
            "tiles": tile_meta,
        },
        "timings": {k: round(v, 4) for k, v in timings.items()},
        "alpha_mean": round(float(alpha.mean()), 4),
        "semitransparent_fraction": round(
            float(((alpha > 0.01) & (alpha < 0.99)).mean()), 4
        ),
    }
    logger.info(
        "Removed background with %s on %sx%s in %.2fs (infer %.2fs)",
        model_key,
        width,
        height,
        timings["total"],
        timings["infer_base"],
    )
    return PipelineResult(image=result, metadata=metadata)


def remove_background(
    image: Image.Image,
    model_key: str,
    *,
    service: ModelService,
    settings: Settings | None = None,
    options: PipelineOptions | None = None,
) -> Image.Image:
    """Convenience wrapper returning the RGBA PIL image."""
    return run_pipeline(
        image,
        model_key,
        service=service,
        settings=settings,
        options=options,
    ).image
