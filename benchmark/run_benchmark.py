"""Benchmark candidate background-removal models and pipeline options.

Usage examples:
    # Compare downloaded core models on real + synthetic cases
    python benchmark/run_benchmark.py --mode models

    # Include optional BiRefNet HR checkpoints (requires the [hr] extra)
    python benchmark/run_benchmark.py --mode models --include-hr

    # Evaluate post-processing / tiling configurations with the selected model
    python benchmark/run_benchmark.py --mode advanced --advanced-model ben2

    # Everything
    python benchmark/run_benchmark.py --mode all --include-hr

Each model/configuration runs in its own subprocess so peak RSS and timing are
not polluted by previously loaded models.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BENCH_DIR = ROOT / "benchmark"
REAL_IMAGES_DIR = BENCH_DIR / "images"
SYNTHETIC_DIR = BENCH_DIR / "synthetic"
RESULTS_DIR = BENCH_DIR / "results"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

CORE_MODELS = ["ben2", "birefnet-general", "bria-rmbg", "isnet-general-use"]
HR_MODELS = ["birefnet-hr", "birefnet-hr-matting"]
ADVANCED_REAL_SUBSET = [
    "portrait_avatar.jpg",
    "public_portrait_hair_2.jpg",
    "multiple_glass_cups.png",
]
LARGE_REAL_IMAGE = "large_product_2480x3508.png"


# ---------------------------------------------------------------------------
# Dataset discovery
# ---------------------------------------------------------------------------


def load_manifest() -> dict[str, Any]:
    path = SYNTHETIC_DIR / "manifest.json"
    if not path.is_file():
        return {"cases": []}
    return json.loads(path.read_text(encoding="utf-8"))


def synthetic_cases() -> list[dict[str, Any]]:
    cases = []
    for case in load_manifest().get("cases", []):
        case = dict(case)
        case["path"] = SYNTHETIC_DIR / case["file"]
        case["alpha_path"] = SYNTHETIC_DIR / case["alpha"]
        case["fg_path"] = SYNTHETIC_DIR / case["alpha"].replace("_alpha.png", "_fg.png")
        cases.append(case)
    return cases


def real_images() -> list[Path]:
    return sorted(
        path
        for path in REAL_IMAGES_DIR.glob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS
    )


def all_images() -> list[Path]:
    return real_images() + [case["path"] for case in synthetic_cases()]


def hr_subset_images() -> list[Path]:
    names = {"public_portrait_hair_2.jpg"}
    selected = [path for path in real_images() if path.name in names]
    selected += [
        case["path"]
        for case in synthetic_cases()
        if case["name"]
        in {
            "synthetic_hair_fur",
            "synthetic_semitransparent",
            "synthetic_large_fine_details",
        }
    ]
    return selected


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def alpha_metrics(
    out_alpha: np.ndarray,
    gt_alpha: np.ndarray,
    *,
    out_rgb: np.ndarray | None = None,
    gt_fg: np.ndarray | None = None,
    input_rgb: np.ndarray | None = None,
) -> dict[str, float]:
    diff = np.abs(out_alpha - gt_alpha)
    boundary = (gt_alpha > 0.05) & (gt_alpha < 0.95)
    union = np.maximum(out_alpha >= 0.5, gt_alpha >= 0.5)
    inter = (out_alpha >= 0.5) & (gt_alpha >= 0.5)
    metrics: dict[str, float] = {
        "mae": round(float(diff.mean()), 5),
        "boundary_mae": round(float(diff[boundary].mean()) if boundary.any() else 0.0, 5),
        "iou": round(float(inter.sum() / max(1, union.sum())), 5),
        "sad": round(float(diff.sum() / max(1e-6, gt_alpha.sum())), 5),
    }
    if out_rgb is not None and gt_fg is not None:
        band = (gt_alpha > 0.08) & (gt_alpha < 0.92)
        if band.any():
            metrics["fg_color_mae"] = round(
                float(
                    np.abs(out_rgb.astype(np.float32) - gt_fg.astype(np.float32))[band].mean()
                ),
                3,
            )
            if input_rgb is not None:
                metrics["fg_color_mae_raw"] = round(
                    float(
                        np.abs(
                            input_rgb.astype(np.float32) - gt_fg.astype(np.float32)
                        )[band].mean()
                    ),
                    3,
                )
    return metrics


def evaluate_synthetic_output(case: dict[str, Any], output_path: Path) -> dict[str, float]:
    out = np.asarray(Image.open(output_path).convert("RGBA"), dtype=np.float32)
    alpha = out[..., 3] / 255.0
    rgb = out[..., :3]
    gt_img = Image.open(case["alpha_path"]).convert("L")
    if gt_img.size != (out.shape[1], out.shape[0]):
        gt_img = gt_img.resize((out.shape[1], out.shape[0]), Image.Resampling.LANCZOS)
    gt = np.asarray(gt_img, dtype=np.float32) / 255.0
    gt_fg = None
    if case["fg_path"].is_file():
        gt_fg = np.asarray(Image.open(case["fg_path"]).convert("RGB"), dtype=np.float32)
    input_rgb = np.asarray(Image.open(case["path"]).convert("RGB"), dtype=np.float32)
    return alpha_metrics(alpha, gt, out_rgb=rgb, gt_fg=gt_fg, input_rgb=input_rgb)


def rss_mb() -> float:
    import resource

    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------


def worker_main(args: argparse.Namespace) -> int:
    from backless import PipelineOptions, Settings, load_image, remove_background
    from backless.registry import get_spec
    from backless.runtime import ModelService

    settings = Settings(
        max_cached_models=1,
        cpu_mem_arena=args.cpu_mem_arena,
        device=args.device,
        hr_input_size=args.hr_input_size,
    )
    service = ModelService(settings)
    options = PipelineOptions(
        edge_refine=args.edge_refine,
        decontaminate=args.decontaminate,
        matting=args.matting == "true",
        high_res=args.high_res,
    )
    spec = get_spec(args.model)
    if not service.downloads.is_downloaded(spec):
        print(f"Model {args.model} is not downloaded", file=sys.stderr)
        return 2

    result: dict[str, Any] = {
        "model": args.model,
        "config": args.config,
        "options": {
            "edge_refine": args.edge_refine,
            "decontaminate": args.decontaminate,
            "matting": args.matting == "true",
            "high_res": args.high_res,
        },
        "hr_input_size": args.hr_input_size,
        "images": [],
        "baseline_rss_mb": rss_mb(),
    }
    t0 = time.perf_counter()
    try:
        backend = service.get_backend(args.model)
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to load {args.model}: {exc}", file=sys.stderr)
        return 3
    result["load_seconds"] = round(time.perf_counter() - t0, 3)
    result["providers"] = list(backend.providers)
    result["device"] = backend.device
    result["rss_after_load_mb"] = rss_mb()

    images_dir = Path(args.run_dir) / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    for raw_path in args.images:
        path = Path(raw_path)
        stem = path.stem
        entry: dict[str, Any] = {"name": path.name, "stem": stem, "path": str(path)}
        t_load = time.perf_counter()
        try:
            image = load_image(path, settings)
        except Exception as exc:  # noqa: BLE001
            entry.update({"error": f"{exc.__class__.__name__}: {exc}"})
            result["images"].append(entry)
            continue
        entry["load_s"] = round(time.perf_counter() - t_load, 4)
        entry["width"], entry["height"] = image.size

        t_run = time.perf_counter()
        try:
            res = remove_background(
                image,
                args.model,
                service=service,
                settings=settings,
                options=options,
            )
        except Exception as exc:  # noqa: BLE001
            entry.update({"error": f"{exc.__class__.__name__}: {exc}"})
            result["images"].append(entry)
            continue
        entry["pipeline_s"] = round(time.perf_counter() - t_run, 4)
        out_path = images_dir / f"{stem}__{args.model}.png"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        res.save(out_path, compress_level=4)
        entry["output"] = str(out_path)
        alpha = np.asarray(res.getchannel("A"), dtype=np.float32) / 255.0
        entry["alpha_mean"] = round(float(alpha.mean()), 4)
        entry["semitransparent_fraction"] = round(
            float(((alpha > 0.01) & (alpha < 0.99)).mean()), 4
        )
        # pipeline timings are logged but not returned by helper; capture wall
        entry["rss_mb"] = rss_mb()
        result["images"].append(entry)
    result["peak_rss_mb"] = rss_mb()
    result["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out_file = Path(args.run_dir) / "result.json"
    out_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Worker done: {args.model}/{args.config} -> {out_file}")
    return 0


# ---------------------------------------------------------------------------
# Runner helpers
# ---------------------------------------------------------------------------


def run_worker(
    *,
    model: str,
    config: str,
    images: list[Path],
    run_dir: Path,
    opts: dict[str, str],
    device: str,
    hr_input_size: int,
    cpu_mem_arena: bool,
    timeout: int | None = None,
) -> dict[str, Any] | None:
    run_dir.mkdir(parents=True, exist_ok=True)
    if not images:
        return None
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        "--model",
        model,
        "--config",
        config,
        "--run-dir",
        str(run_dir),
        "--device",
        device,
        "--hr-input-size",
        str(hr_input_size),
        "--edge-refine",
        opts.get("edge_refine", "off"),
        "--decontaminate",
        opts.get("decontaminate", "off"),
        "--matting",
        opts.get("matting", "false"),
        "--high-res",
        opts.get("high_res", "off"),
        "--images",
        *[str(p) for p in images],
    ]
    if cpu_mem_arena:
        cmd.append("--cpu-mem-arena")
    log_path = run_dir / "worker.log"
    with open(log_path, "w", encoding="utf-8") as log:
        completed = subprocess.run(
            cmd,
            cwd=str(ROOT),
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
    result_path = run_dir / "result.json"
    if completed.returncode != 0 or not result_path.is_file():
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]
        print(
            f"Worker failed ({completed.returncode}) for {model}/{config}:\n"
            + "\n".join(tail),
            file=sys.stderr,
        )
        return None
    return json.loads(result_path.read_text(encoding="utf-8"))


def worker_summary(data: dict[str, Any]) -> dict[str, Any]:
    ok = [item for item in data.get("images", []) if "error" not in item]
    loads = [item["load_s"] for item in ok]
    totals = [item["pipeline_s"] for item in ok]
    return {
        "model": data["model"],
        "config": data["config"],
        "device": data.get("device"),
        "providers": data.get("providers"),
        "load_seconds": data.get("load_seconds"),
        "peak_rss_mb": data.get("peak_rss_mb"),
        "rss_after_load_mb": data.get("rss_after_load_mb"),
        "items_ok": len(ok),
        "items_error": len(data.get("images", [])) - len(ok),
        "avg_load_s": round(sum(loads) / len(loads), 3) if loads else None,
        "avg_pipeline_s": round(sum(totals) / len(totals), 3) if totals else None,
        "median_pipeline_s": (
            round(float(np.median(totals)), 3) if totals else None
        ),
        "avg_pixels_mp": (
            round(float(np.mean([item["width"] * item["height"] for item in ok])) / 1e6, 2)
            if ok
            else None
        ),
    }


# ---------------------------------------------------------------------------
# Visual sheets
# ---------------------------------------------------------------------------


def _composite_on_checker(path: Path, cell: int) -> Image.Image:
    rgba = Image.open(path).convert("RGBA")
    rgba.thumbnail((cell - 6, cell - 6), Image.Resampling.LANCZOS)
    yy, xx = np.indices((rgba.height, rgba.width))
    chk = (yy // 12 + xx // 12) % 2
    bg = np.zeros((rgba.height, rgba.width, 4), dtype=np.uint8)
    bg[..., 0] = np.where(chk == 0, 55, 92)
    bg[..., 1] = np.where(chk == 0, 60, 97)
    bg[..., 2] = np.where(chk == 0, 70, 107)
    bg[..., 3] = 255
    return Image.alpha_composite(Image.fromarray(bg, "RGBA"), rgba).convert("RGB")


def make_comparison_sheets(
    model_runs: dict[str, dict[str, Any]],
    out_dir: Path,
    *,
    sheet_name: str = "overview.png",
    cell: int = 210,
) -> None:
    sheets_dir = out_dir / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    models = list(model_runs.keys())
    all_cases: list[tuple[str, Path, Path | None]] = []
    for path in real_images():
        all_cases.append((path.stem, path, None))
    for case in synthetic_cases():
        all_cases.append((case["name"], case["path"], case["alpha_path"]))

    # Combined overview (only cases present for every model; for HR subset
    # some cases are absent so they are simply skipped for those columns).
    def find_output(run: dict[str, Any], stem: str) -> Path | None:
        for item in run.get("images", []):
            if item.get("stem") == stem and item.get("output"):
                out = Path(item["output"])
                if out.is_file():
                    return out
        return None

    rows: list[tuple[str, Path, Path | None]] = []
    for stem, src, gt in all_cases:
        if any(find_output(run, stem) for run in model_runs.values()):
            rows.append((stem, src, gt))

    cols = 1 + len(models)  # input + models
    header = 24
    cell_h = cell + header
    overview = Image.new("RGB", (cols * cell, len(rows) * cell_h), (26, 30, 38))
    draw = ImageDraw.Draw(overview)
    for row, (stem, src, gt_path) in enumerate(rows):
        y = row * cell_h
        original = Image.open(src).convert("RGB")
        original.thumbnail((cell - 6, cell - 6), Image.Resampling.LANCZOS)
        overview.paste(original, (0 + (cell - original.width) // 2, y + header))
        draw.text((4, y + 4), stem, fill=(255, 255, 255))

        for col, model in enumerate(models):
            x = (col + 1) * cell
            out = find_output(model_runs[model], stem)
            if out is not None:
                comp = _composite_on_checker(out, cell)
                overview.paste(comp, (x + (cell - comp.width) // 2, y + header))
                draw.text((x + 4, y + 4), model, fill=(180, 220, 255))
            else:
                draw.text((x + 4, y + 4), model, fill=(120, 120, 130))
                draw.text((x + 4, y + header + 10), "(not run)", fill=(100, 100, 110))

    overview.save(sheets_dir / sheet_name, compress_level=4)
    print(f"Wrote {sheets_dir / sheet_name}")


# ---------------------------------------------------------------------------
# Main benchmark modes
# ---------------------------------------------------------------------------


def run_model_benchmark(args: argparse.Namespace, out_dir: Path, models: list[str]) -> dict[str, Any]:
    from backless.registry import get_spec

    results: dict[str, Any] = {}
    out_dir.mkdir(parents=True, exist_ok=True)
    base_opts = {
        "edge_refine": "off",
        "decontaminate": "off",
        "matting": "false",
        "high_res": "off",
    }
    for model in models:
        spec = get_spec(model)
        images = hr_subset_images() if spec.requires_extra == "hr" else all_images()
        print(f"\n=== Model {model} ({len(images)} images) ===", flush=True)
        run_dir = out_dir / "runs" / model
        data = run_worker(
            model=model,
            config="base",
            images=images,
            run_dir=run_dir,
            opts=base_opts,
            device=args.device,
            hr_input_size=args.hr_input_size,
            cpu_mem_arena=args.cpu_mem_arena,
        )
        if data is None:
            continue
        synthetic_metrics: dict[str, Any] = {}
        for case in synthetic_cases():
            item = next((i for i in data["images"] if i.get("stem") == case["name"]), None)
            if not item or not item.get("output"):
                continue
            try:
                synthetic_metrics[case["name"]] = evaluate_synthetic_output(
                    case, Path(item["output"])
                )
            except Exception as exc:  # noqa: BLE001
                synthetic_metrics[case["name"]] = {"error": str(exc)}
        results[model] = {
            "spec": spec.to_public_dict(default_model="ben2"),
            "worker": data,
            "summary": worker_summary(data),
            "synthetic": synthetic_metrics,
        }
        print(json.dumps(results[model]["summary"], ensure_ascii=False), flush=True)
        for case_name, metrics in synthetic_metrics.items():
            print(f"  {case_name}: {metrics}", flush=True)
    return results


def aggregate_synthetic(results: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for model, entry in results.get("models", {}).items():
        cases = entry.get("synthetic", {})
        if not cases:
            continue
        keys = ["mae", "boundary_mae", "iou", "sad"]
        agg = {}
        for key in keys:
            vals = [m[key] for m in cases.values() if key in m]
            if vals:
                agg[f"{key}_mean"] = round(float(np.mean(vals)), 5)
        agg["cases"] = sorted(cases.keys())
        summary[model] = agg
    return summary


def run_advanced_benchmark(
    args: argparse.Namespace, out_dir: Path, model: str
) -> dict[str, Any]:
    synthetic_by_stem = {case["path"].stem: case["path"] for case in synthetic_cases()}
    regular_real = [
        path
        for path in real_images()
        if path.name in {"public_portrait_hair_2.jpg", "multiple_glass_cups.png"}
    ]
    regular_synthetic_stems = [
        "synthetic_hair_fur",
        "synthetic_semitransparent",
        "synthetic_large_fine_details",
    ]
    regular_images = regular_real + [
        synthetic_by_stem[stem] for stem in regular_synthetic_stems if stem in synthetic_by_stem
    ]
    matting_images = [
        synthetic_by_stem[stem]
        for stem in ("synthetic_hair_fur", "synthetic_semitransparent")
        if stem in synthetic_by_stem
    ] + [p for p in regular_real if p.name == "public_portrait_hair_2.jpg"]
    large_images = [
        synthetic_by_stem[stem]
        for stem in ("synthetic_large_fine_details",)
        if stem in synthetic_by_stem
    ] + [p for p in real_images() if p.name == LARGE_REAL_IMAGE]

    base = {"edge_refine": "off", "decontaminate": "off", "matting": "false", "high_res": "off"}
    configs: list[tuple[str, dict[str, str], list[Path]]] = [
        ("base", dict(base), regular_images),
        ("edge_refine", {**base, "edge_refine": "on"}, regular_images),
        ("decontaminate", {**base, "decontaminate": "on"}, regular_images),
        (
            "edge_and_decontaminate",
            {**base, "edge_refine": "on", "decontaminate": "on"},
            regular_images,
        ),
        ("matting", {**base, "matting": "true"}, matting_images),
        ("tiled_high_res", {**base, "high_res": "on"}, large_images),
    ]
    results: dict[str, Any] = {}
    for config_name, opts, images in configs:
        print(f"\n=== Advanced {model}/{config_name} ({len(images)} images) ===", flush=True)
        run_dir = out_dir / "runs" / f"{model}__{config_name}"
        data = run_worker(
            model=model,
            config=config_name,
            images=images,
            run_dir=run_dir,
            opts=opts,
            device=args.device,
            hr_input_size=args.hr_input_size,
            cpu_mem_arena=args.cpu_mem_arena,
        )
        if data is None:
            continue
        synthetic_metrics: dict[str, Any] = {}
        for case in synthetic_cases():
            item = next((i for i in data["images"] if i.get("stem") == case["name"]), None)
            if not item or not item.get("output"):
                continue
            try:
                synthetic_metrics[case["name"]] = evaluate_synthetic_output(
                    case, Path(item["output"])
                )
            except Exception as exc:  # noqa: BLE001
                synthetic_metrics[case["name"]] = {"error": str(exc)}
        results[config_name] = {
            "options": opts,
            "worker": data,
            "summary": worker_summary(data),
            "synthetic": synthetic_metrics,
        }
    return results


def write_report(payload: dict[str, Any], out_dir: Path) -> None:
    lines: list[str] = []
    lines.append("# Benchmark results")
    lines.append("")
    lines.append(f"Generated: {payload.get('generated_at')}")
    lines.append("")
    env = payload.get("environment", {})
    lines.append("## Environment")
    lines.append("")
    lines.append(f"- Python: `{env.get('python')}`")
    lines.append(f"- Platform: `{env.get('platform')}`")
    lines.append(f"- Device setting: `{env.get('device')}`")
    lines.append(f"- HR input size: `{env.get('hr_input_size')}`")
    lines.append(f"- CPU mem arena: `{env.get('cpu_mem_arena')}`")
    lines.append("")
    models = payload.get("models", {})
    if models:
        lines.append("## Candidate models")
        lines.append("")
        lines.append("| Model | License | Commercial | Input | Size | Avg pipeline (s) | Avg load (s) | Peak RSS (MB) |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for key, entry in models.items():
            spec = entry.get("spec", {})
            summary = entry.get("summary", {})
            size_mb = round((spec.get("size_bytes") or 0) / (1024 * 1024))
            lines.append(
                "| {title} (`{key}`) | {license} | {commercial} | {input}px | {size} MB | {t} | {l} | {rss} |".format(
                    title=spec.get("title", key),
                    key=key,
                    license=spec.get("license", ""),
                    commercial={
                        "yes": "yes",
                        "no": "no — license required",
                        "check": "verify",
                    }.get(spec.get("commercial_use", ""), spec.get("commercial_use", "")),
                    input=spec.get("input_size", ""),
                    size=size_mb,
                    t=summary.get("avg_pipeline_s"),
                    l=summary.get("load_seconds"),
                    rss=summary.get("peak_rss_mb"),
                )
            )
        lines.append("")
        agg = payload.get("synthetic_summary", {})
        if agg:
            lines.append("## Synthetic ground-truth quality")
            lines.append("")
            lines.append("Lower MAE/SAD and higher IoU are better. Boundary MAE is measured on GT pixels with 0.05 < alpha < 0.95.")
            lines.append("")
            lines.append("| Model | MAE mean | Boundary MAE mean | IoU mean | SAD mean |")
            lines.append("|---|---|---|---|---|")
            for model, m in agg.items():
                lines.append(
                    f"| `{model}` | {m.get('mae_mean')} | {m.get('boundary_mae_mean')} | {m.get('iou_mean')} | {m.get('sad_mean')} |"
                )
            lines.append("")
            case_names = sorted({c for entry in models.values() for c in entry.get("synthetic", {})})
            for metric in ("mae", "boundary_mae", "iou"):
                lines.append(f"### Per-case {metric}")
                lines.append("")
                header = "| Model | " + " | ".join(case_names) + " |"
                lines.append(header)
                lines.append("|" + "---|" * (len(case_names) + 1))
                for model, entry in models.items():
                    row = []
                    for case in case_names:
                        val = entry.get("synthetic", {}).get(case, {}).get(metric)
                        row.append("—" if val is None else str(val))
                    lines.append(f"| `{model}` | " + " | ".join(row) + " |")
                lines.append("")
        lines.append("## Per-image timings (seconds, pipeline wall time)")
        lines.append("")
        stems = sorted({item.get("stem") for entry in models.values() for item in entry.get("worker", {}).get("images", [])})
        lines.append("| Image | " + " | ".join(f"`{m}`" for m in models) + " |")
        lines.append("|" + "---|" * (len(models) + 1))
        for stem in stems:
            row = []
            for model, entry in models.items():
                item = next(
                    (i for i in entry.get("worker", {}).get("images", []) if i.get("stem") == stem),
                    None,
                )
                row.append("—" if not item or "pipeline_s" not in item else str(item["pipeline_s"]))
            lines.append(f"| `{stem}` | " + " | ".join(row) + " |")
        lines.append("")

    advanced = payload.get("advanced")
    if advanced:
        lines.append("## Advanced pipeline evaluation")
        lines.append("")
        lines.append(f"Model: `{payload.get('advanced_model')}`")
        lines.append("")
        lines.append("| Config | Avg pipeline (s) | Peak RSS (MB) | " + " | ".join(
            f"{k} MAE" for k in ("synthetic_hair_fur", "synthetic_semitransparent")
        ) + " | fg color MAE (semitransparent) |")
        lines.append("|---|---|---|" + "---|" * 3)
        for name, entry in advanced.items():
            syn = entry.get("synthetic", {})
            hair = syn.get("synthetic_hair_fur", {})
            semi = syn.get("synthetic_semitransparent", {})
            lines.append(
                "| {name} | {t} | {rss} | {hm} | {sm} | {sf} |".format(
                    name=name,
                    t=entry.get("summary", {}).get("avg_pipeline_s"),
                    rss=entry.get("summary", {}).get("peak_rss_mb"),
                    hm=hair.get("mae", "—"),
                    sm=semi.get("mae", "—"),
                    sf=semi.get("fg_color_mae", "—"),
                )
            )
        lines.append("")
        lines.append("Detailed metrics (all synthetic cases) are in `results.json`.")
        lines.append("")

    lines.append("## Visual comparison")
    lines.append("")
    lines.append("See `sheets/overview.png` for side-by-side outputs on a checkerboard.")
    lines.append("")
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Backless benchmark runner")
    parser.add_argument("--mode", choices=["models", "advanced", "all"], default="all")
    parser.add_argument("--models", default=",".join(CORE_MODELS))
    parser.add_argument("--include-hr", action="store_true")
    parser.add_argument("--advanced-model", default="ben2")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--hr-input-size", type=int, default=1024)
    parser.add_argument("--cpu-mem-arena", action="store_true")
    parser.add_argument("--out", default=str(RESULTS_DIR))
    # worker-only arguments
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--config", default="base")
    parser.add_argument("--run-dir")
    parser.add_argument("--edge-refine", default="off")
    parser.add_argument("--decontaminate", default="off")
    parser.add_argument("--matting", default="false")
    parser.add_argument("--high-res", default="off")
    parser.add_argument("--images", nargs="*")
    args = parser.parse_args()

    if args.worker:
        if not args.model or not args.run_dir or not args.images:
            print("Worker requires --model, --run-dir and --images", file=sys.stderr)
            return 2
        return worker_main(args)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    if args.include_hr:
        for m in HR_MODELS:
            if m not in models:
                models.append(m)

    payload: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "device": args.device,
            "hr_input_size": args.hr_input_size,
            "cpu_mem_arena": args.cpu_mem_arena,
        },
        "models": {},
    }

    previous: dict[str, Any] = {}
    if (out_dir / "results.json").is_file():
        try:
            previous = json.loads((out_dir / "results.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}

    if args.mode in ("models", "all"):
        new_models = run_model_benchmark(args, out_dir, models)
        payload["models"] = {**previous.get("models", {}), **new_models}
        payload["synthetic_summary"] = aggregate_synthetic(payload)
        core_runs = {
            k: v["worker"]
            for k, v in payload["models"].items()
            if k not in HR_MODELS
        }
        hr_runs = {
            k: v["worker"]
            for k, v in payload["models"].items()
            if k in HR_MODELS
        }
        if core_runs:
            make_comparison_sheets(core_runs, out_dir, sheet_name="overview.png")
        if hr_runs:
            make_comparison_sheets(hr_runs, out_dir, sheet_name="overview_hr.png")
    elif previous:
        payload["models"] = previous.get("models", {})
        payload["synthetic_summary"] = previous.get("synthetic_summary", {})
        if previous.get("advanced"):
            payload["advanced"] = previous["advanced"]
            payload["advanced_model"] = previous.get("advanced_model")

    if args.mode in ("advanced", "all"):
        payload["advanced_model"] = args.advanced_model
        payload["advanced"] = run_advanced_benchmark(
            args, out_dir, args.advanced_model
        )

    results_path = out_dir / "results.json"
    results_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_report(payload, out_dir)
    print(f"\nWrote {results_path} and {out_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
