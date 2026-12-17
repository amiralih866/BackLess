"""Interactive background-removal review app.

Walks through every image under ./media, asks the user whether the background
should be removed, and writes results into ./export using the same directory
tree. Images the user skips are copied to ./export unchanged.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import tempfile
import threading
import uuid
import webbrowser
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image

from backless import (
    ImageDecodeError,
    ImageTooLargeError,
    PipelineOptions,
    Settings,
    get_settings,
    load_image,
    remove_background,
)
from backless.errors import ModelNotDownloadedError, ModelUnavailableError
from backless.registry import get_spec, is_known
from backless.runtime import ModelService

BASE_DIR = Path(__file__).resolve().parent
MEDIA_DIR = BASE_DIR / "media"
EXPORT_DIR = BASE_DIR / "export"
STATE_FILE = BASE_DIR / ".rembg_state.json"

SETTINGS: Settings = get_settings()
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

DATA_LOCK = threading.RLock()
PROCESS_LOCK = threading.Lock()
PROCESSING: dict[str, str | None] = {"path": None}

BULK_LOCK = threading.RLock()
BULK_CANCEL = threading.Event()
BULK_THREAD: threading.Thread | None = None

STATE: dict[str, dict] = {}
SOURCES: list[Path] = []
SOURCE_KEYS: set[str] = set()


# ---------------------------------------------------------------------------
# Model loading
# ---------------------------------------------------------------------------


MODEL = ModelService(SETTINGS)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_safe_rel(rel: str) -> bool:
    try:
        pure = PurePosixPath(rel)
    except TypeError:
        return False
    if pure.is_absolute() or not pure.parts:
        return False
    return all(part not in ("", ".", "..") for part in pure.parts)


def _url_for(prefix: str, rel: str) -> str:
    quoted = "/".join(quote(part, safe="") for part in PurePosixPath(rel).parts)
    return f"/{prefix}/{quoted}"


def _export_path(rel: str) -> Path | None:
    if not _is_safe_rel(rel):
        return None
    target = (EXPORT_DIR / rel).resolve()
    try:
        target.relative_to(EXPORT_DIR.resolve())
    except ValueError:
        return None
    return target


def _output_referenced_locked(rel: str, exclude_source: str | None = None) -> bool:
    for source_key, item in STATE.items():
        if source_key == exclude_source:
            continue
        if item.get("output") == rel:
            return True
    return False


def _remove_export_file_locked(rel: str) -> None:
    target = _export_path(rel)
    if target is None:
        return
    try:
        target.unlink()
    except FileNotFoundError:
        return
    except OSError:
        app.logger.warning("Could not remove stale export file: %s", target)


def _plan_output_locked(source_key: str) -> str:
    """Choose the export path for a processed image (collision-safe)."""
    src = PurePosixPath(source_key)
    ext = src.suffix.lower()
    if ext in (".png", ".webp"):
        natural = src
        suffix = src.suffix
    else:
        natural = src.with_suffix(".png")
        suffix = ".png"

    def taken(candidate: str) -> bool:
        if candidate != source_key and candidate in SOURCE_KEYS:
            return True
        return _output_referenced_locked(candidate, exclude_source=source_key)

    if not taken(natural.as_posix()):
        return natural.as_posix()

    base = f"{src.stem}_rembg"
    candidate = src.with_name(f"{base}{suffix}")
    counter = 2
    while taken(candidate.as_posix()):
        candidate = src.with_name(f"{base}_{counter}{suffix}")
        counter += 1
    return candidate.as_posix()


def _save_pil_atomic(image: Image.Image, target: Path, fmt: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".rembg-", suffix=target.suffix, dir=target.parent
    )
    os.close(fd)
    try:
        if fmt == "WEBP":
            image.save(tmp_name, format="WEBP", quality=95, method=4)
        else:
            image.save(tmp_name, format="PNG", optimize=True)
        os.replace(tmp_name, target)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _copy_original_atomic(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".rembg-", suffix=target.suffix, dir=target.parent
    )
    os.close(fd)
    try:
        shutil.copy2(source, tmp_name)
        os.replace(tmp_name, target)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# State, scanning and serialization
# ---------------------------------------------------------------------------


def _scan_sources() -> list[Path]:
    if not MEDIA_DIR.is_dir():
        return []
    found: list[Path] = []
    for path in MEDIA_DIR.rglob("*"):
        try:
            if path.is_file() and path.suffix.lower() in IMAGE_EXTS:
                found.append(path.relative_to(MEDIA_DIR))
        except OSError:
            continue
    found.sort(key=lambda rel: rel.as_posix().casefold())
    return found


def load_state() -> None:
    global STATE
    if not STATE_FILE.exists():
        STATE = {}
        return
    try:
        payload = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        items = payload.get("items", {})
    except (OSError, TypeError, json.JSONDecodeError) as exc:
        app.logger.warning("Could not read state file %s: %s", STATE_FILE, exc)
        STATE = {}
        return

    clean: dict[str, dict] = {}
    if isinstance(items, dict):
        for key, item in items.items():
            if not isinstance(key, str) or not _is_safe_rel(key):
                continue
            if not isinstance(item, dict):
                continue
            status = item.get("status")
            output = item.get("output")
            if status not in ("removed", "kept") or not isinstance(output, str):
                continue
            if not _is_safe_rel(output):
                continue
            clean[key] = item
    STATE = clean


def save_state_locked() -> None:
    payload = {"version": 1, "saved_at": _now_iso(), "items": STATE}
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp, STATE_FILE)


def refresh_sources_locked() -> None:
    """Rescan ./media and drop state entries that no longer match disk."""
    global SOURCES, SOURCE_KEYS

    SOURCES = _scan_sources()
    SOURCE_KEYS = {rel.as_posix() for rel in SOURCES}

    stale_outputs: list[str] = []
    for source_key in list(STATE):
        source = MEDIA_DIR / source_key
        item = STATE[source_key]
        if source_key not in SOURCE_KEYS:
            stale_outputs.append(item.get("output", ""))
            del STATE[source_key]
            continue
        try:
            stat = source.stat()
        except OSError:
            stale_outputs.append(item.get("output", ""))
            del STATE[source_key]
            continue
        if (
            item.get("source_mtime_ns") != stat.st_mtime_ns
            or item.get("source_size") != stat.st_size
        ):
            stale_outputs.append(item.get("output", ""))
            del STATE[source_key]
            continue
        output = item.get("output", "")
        target = _export_path(output)
        if target is None or not target.is_file():
            stale_outputs.append(output)
            del STATE[source_key]

    for output_rel in stale_outputs:
        if output_rel and not _output_referenced_locked(output_rel):
            _remove_export_file_locked(output_rel)

    if stale_outputs:
        save_state_locked()


def _counts_locked() -> dict:
    total = len(SOURCES)
    removed = kept = 0
    for rel in SOURCES:
        item = STATE.get(rel.as_posix())
        if not item:
            continue
        if item.get("status") == "removed":
            removed += 1
        elif item.get("status") == "kept":
            kept += 1
    return {
        "total": total,
        "pending": total - removed - kept,
        "removed": removed,
        "kept": kept,
        "done": removed + kept,
    }


def _serialize_locked(source_key: str) -> dict:
    item = STATE.get(source_key)
    pure = PurePosixPath(source_key)
    parent = pure.parent.as_posix()
    output = item.get("output") if item else None
    model_key = item.get("model") if item else None
    model_title = None
    if model_key and is_known(model_key):
        model_title = get_spec(model_key).title
    return {
        "path": source_key,
        "name": pure.name,
        "dir": "" if parent == "." else parent,
        "status": item.get("status") if item else "pending",
        "output": output,
        "model": model_key,
        "model_title": model_title,
        "src_url": _url_for("media", source_key),
        "out_url": _url_for("export", output) if output else None,
        "updated_at": item.get("updated_at") if item else None,
    }


def _state_payload_locked() -> dict:
    return {
        "items": [_serialize_locked(rel.as_posix()) for rel in SOURCES],
        "counts": _counts_locked(),
        "model": MODEL.active_info(),
        "models": MODEL.list_models(),
        "default_model": MODEL.default_model,
        "device": MODEL.device_summary(),
        "media_dir": str(MEDIA_DIR),
        "export_dir": str(EXPORT_DIR),
        "supported_extensions": sorted(IMAGE_EXTS),
    }


# ---------------------------------------------------------------------------
# Bulk queue
# ---------------------------------------------------------------------------


def _empty_bulk_state() -> dict:
    return {
        "id": None,
        "state": "idle",
        "total": 0,
        "done": 0,
        "succeeded": 0,
        "failed": 0,
        "current_index": -1,
        "current": None,
        "items": [],
        "last_result": None,
        "model_loaded": None,
        "loading_model": None,
        "cancel_requested": False,
        "started_at": None,
        "finished_at": None,
        "message": None,
        "error": None,
    }


BULK: dict = _empty_bulk_state()


def _bulk_snapshot_locked() -> dict:
    snapshot = {
        key: value
        for key, value in BULK.items()
        if key not in ("items", "last_result")
    }
    snapshot["items"] = [dict(item) for item in BULK.get("items", [])]
    last = BULK.get("last_result")
    snapshot["last_result"] = dict(last) if isinstance(last, dict) else None
    return snapshot


def _bulk_remove_one(
    rel: str, model_key: str, options: PipelineOptions
) -> dict:
    """Remove the background for one image and commit its state."""
    source = MEDIA_DIR / rel
    image = load_image(source, SETTINGS)
    result = remove_background(
        image,
        model_key,
        service=MODEL,
        settings=SETTINGS,
        options=options,
    )
    with DATA_LOCK:
        out_rel = _plan_output_locked(rel)
        target = _export_path(out_rel)
        if target is None:
            raise RuntimeError("مسیر خروجی نامعتبر است.")
        fmt = "WEBP" if PurePosixPath(out_rel).suffix.lower() == ".webp" else "PNG"
        _save_pil_atomic(result, target, fmt)

        old = STATE.get(rel)
        old_output = old.get("output") if old else None
        if (
            old_output
            and old_output != out_rel
            and not _output_referenced_locked(old_output, exclude_source=rel)
        ):
            _remove_export_file_locked(old_output)

        stat = source.stat()
        STATE[rel] = {
            "status": "removed",
            "output": out_rel,
            "model": model_key,
            "source_mtime_ns": stat.st_mtime_ns,
            "source_size": stat.st_size,
            "updated_at": _now_iso(),
        }
        save_state_locked()
        return _serialize_locked(rel)


def _bulk_copy_one(rel: str) -> dict:
    """Copy one source file unchanged into the export tree."""
    source = MEDIA_DIR / rel
    if not source.is_file():
        raise FileNotFoundError(rel)
    with DATA_LOCK:
        target = _export_path(rel)
        if target is None:
            raise RuntimeError("مسیر خروجی نامعتبر است.")
        _copy_original_atomic(source, target)

        old = STATE.get(rel)
        old_output = old.get("output") if old else None
        if (
            old_output
            and old_output != rel
            and not _output_referenced_locked(old_output, exclude_source=rel)
        ):
            _remove_export_file_locked(old_output)

        stat = source.stat()
        STATE[rel] = {
            "status": "kept",
            "output": rel,
            "source_mtime_ns": stat.st_mtime_ns,
            "source_size": stat.st_size,
            "updated_at": _now_iso(),
        }
        save_state_locked()
        return _serialize_locked(rel)


def _bulk_mark_error(entry: dict, message: str) -> None:
    with BULK_LOCK:
        entry["status"] = "error"
        entry["error"] = message
        BULK["done"] += 1
        BULK["failed"] += 1


def _bulk_worker(job_id: str, options: PipelineOptions) -> None:
    active_model: str | None = None
    final_state = "done"
    try:
        total = len(BULK.get("items", []))
        for index in range(total):
            with BULK_LOCK:
                if BULK.get("id") != job_id:
                    return
                if BULK_CANCEL.is_set():
                    BULK["cancel_requested"] = True
                    final_state = "cancelled"
                    break
                entry = BULK["items"][index]
                BULK["current_index"] = index
                BULK["current"] = entry["path"]
                entry["status"] = "processing"

            PROCESSING["path"] = entry["path"]
            try:
                if entry["action"] == "copy":
                    item = _bulk_copy_one(entry["path"])
                else:
                    model_key = entry["model"]
                    if model_key != active_model:
                        if active_model:
                            MODEL.unload(active_model)
                            active_model = None
                        with BULK_LOCK:
                            BULK["loading_model"] = model_key
                            BULK["model_loaded"] = None
                        MODEL.get_backend(model_key)
                        active_model = model_key
                        with BULK_LOCK:
                            BULK["loading_model"] = None
                            BULK["model_loaded"] = active_model
                    item = _bulk_remove_one(entry["path"], model_key, options)

                with BULK_LOCK:
                    entry.update(
                        {
                            "status": "done",
                            "output": item.get("output"),
                            "out_url": item.get("out_url"),
                            "model": item.get("model"),
                            "model_title": item.get("model_title"),
                            "error": None,
                        }
                    )
                    BULK["done"] += 1
                    BULK["succeeded"] += 1
                    BULK["last_result"] = dict(entry)
            except ModelNotDownloadedError:
                _bulk_mark_error(entry, "مدل انتخاب‌شده دانلود نشده است.")
            except ModelUnavailableError as exc:
                _bulk_mark_error(entry, str(exc))
            except (ImageDecodeError, ImageTooLargeError) as exc:
                _bulk_mark_error(entry, str(exc))
            except Exception as exc:  # noqa: BLE001 - reported per item
                app.logger.exception("Bulk item failed for %s", entry["path"])
                _bulk_mark_error(entry, f"{exc.__class__.__name__}: {exc}"[:800])
            finally:
                PROCESSING["path"] = None
                with BULK_LOCK:
                    BULK["loading_model"] = None

            if BULK_CANCEL.is_set():
                final_state = "cancelled"
                break
    except Exception as exc:  # noqa: BLE001 - reflected in job state
        app.logger.exception("Bulk job failed")
        final_state = "error"
        with BULK_LOCK:
            BULK["error"] = f"{exc.__class__.__name__}: {exc}"[:800]
    finally:
        with BULK_LOCK:
            used_models = any(
                entry.get("action") == "remove"
                for entry in BULK.get("items", [])
            )
        if used_models:
            try:
                MODEL.unload_all()
            except Exception:  # noqa: BLE001 - best effort cleanup
                app.logger.exception("Could not unload models after bulk job")
        with BULK_LOCK:
            if (
                final_state == "done"
                and BULK_CANCEL.is_set()
                and BULK.get("done", 0) < BULK.get("total", 0)
            ):
                final_state = "cancelled"
            BULK["state"] = final_state
            BULK["current"] = None
            BULK["current_index"] = -1
            BULK["model_loaded"] = None
            BULK["loading_model"] = None
            BULK["finished_at"] = _now_iso()
            if final_state == "cancelled":
                BULK["message"] = (
                    f"صف متوقف شد؛ {BULK['done']} از {BULK['total']} تصویر پردازش شد."
                )
            elif final_state == "error":
                BULK["message"] = BULK.get("error") or "اجرای صف با خطا مواجه شد."
            else:
                BULK["message"] = (
                    f"{BULK['succeeded']} از {BULK['total']} تصویر با موفقیت پردازش شد."
                )
        try:
            PROCESS_LOCK.release()
        except RuntimeError:
            pass


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/")
def index():
    MODEL.start_default()
    return render_template("index.html", model_name=MODEL.default_model)


@app.get("/media/<path:rel>")
def serve_media(rel: str):
    return send_from_directory(MEDIA_DIR, rel, max_age=0)


@app.get("/export/<path:rel>")
def serve_export(rel: str):
    return send_from_directory(EXPORT_DIR, rel, max_age=0)


@app.get("/api/state")
def api_state():
    MODEL.start_default()
    with DATA_LOCK:
        return jsonify(_state_payload_locked())


@app.get("/api/models")
def api_models():
    return jsonify(
        {
            "models": MODEL.list_models(),
            "default_model": MODEL.default_model,
            "device": MODEL.device_summary(),
            "settings": {
                "model_dir": str(SETTINGS.model_dir),
                "max_image_pixels": SETTINGS.max_image_pixels,
                "device": SETTINGS.device,
            },
        }
    )


@app.post("/api/models/download")
def api_models_download():
    data = request.get_json(silent=True) or {}
    key = data.get("model")
    if not isinstance(key, str) or not is_known(key):
        return jsonify({"error": "مدل انتخاب‌شده پیدا نشد."}), 404
    info = MODEL.model_info(key)
    if not info.get("backend_available"):
        return (
            jsonify(
                {
                    "error": info.get("error") or "این مدل در این سیستم قابل اجرا نیست.",
                    "model": info,
                }
            ),
            400,
        )
    MODEL.downloads.start(get_spec(key))
    if key == MODEL.default_model:
        # Keep the previously selected default hot for the next request.
        MODEL.ensure_ready_async(key)
    return jsonify({"model": MODEL.model_info(key)})


@app.post("/api/models/select")
def api_models_select():
    data = request.get_json(silent=True) or {}
    key = data.get("model")
    if not isinstance(key, str) or not is_known(key):
        return jsonify({"error": "مدل انتخاب‌شده پیدا نشد."}), 404
    try:
        MODEL.select_default(key)
    except ModelUnavailableError as exc:
        return jsonify({"error": str(exc), "model": MODEL.model_info(key)}), 409
    except ModelNotDownloadedError as exc:
        return (
            jsonify(
                {
                    "error": str(exc),
                    "code": "model_not_downloaded",
                    "model": MODEL.model_info(key),
                }
            ),
            409,
        )
    return jsonify(
        {
            "model": MODEL.active_info(),
            "default_model": MODEL.default_model,
            "models": MODEL.list_models(),
        }
    )


@app.get("/api/status")
def api_status():
    with DATA_LOCK:
        return jsonify(
            {
                "counts": _counts_locked(),
                "model": MODEL.active_info(),
                "models": MODEL.list_models(),
                "default_model": MODEL.default_model,
                "processing": PROCESSING["path"],
            }
        )


@app.post("/api/rescan")
def api_rescan():
    with DATA_LOCK:
        refresh_sources_locked()
        return jsonify(_state_payload_locked())


def _pipeline_options_from_payload(data: dict) -> PipelineOptions:
    raw = data.get("options")
    if not isinstance(raw, dict):
        return PipelineOptions()
    kwargs: dict = {}
    if raw.get("edge_refine") in ("off", "auto", "on"):
        kwargs["edge_refine"] = raw["edge_refine"]
    if raw.get("decontaminate") in ("off", "auto", "on"):
        kwargs["decontaminate"] = raw["decontaminate"]
    if raw.get("high_res") in ("off", "auto", "on"):
        kwargs["high_res"] = raw["high_res"]
    if isinstance(raw.get("matting"), bool):
        kwargs["matting"] = raw["matting"]
    return PipelineOptions(**kwargs)


@app.post("/api/process")
def api_process():
    data = request.get_json(silent=True) or {}
    rel = data.get("path")
    if not isinstance(rel, str) or rel not in SOURCE_KEYS:
        return jsonify({"error": "تصویر انتخاب‌شده پیدا نشد."}), 404

    model_key = data.get("model")
    if model_key is None:
        model_key = MODEL.default_model
    if not isinstance(model_key, str) or not is_known(model_key):
        return jsonify({"error": "مدل انتخاب‌شده پیدا نشد."}), 404

    if not PROCESS_LOCK.acquire(blocking=False):
        return jsonify({"error": "یک تصویر دیگر در حال پردازش است."}), 409

    PROCESSING["path"] = rel
    try:
        source = MEDIA_DIR / rel
        try:
            image = load_image(source, SETTINGS)
        except ImageTooLargeError as exc:
            return jsonify({"error": str(exc)}), 413
        except ImageDecodeError as exc:
            app.logger.warning("Cannot read image %s: %s", source, exc)
            return jsonify({"error": "فایل تصویر قابل خواندن نیست."}), 400

        try:
            result = remove_background(
                image,
                model_key,
                service=MODEL,
                settings=SETTINGS,
                options=_pipeline_options_from_payload(data),
            )
        except ModelNotDownloadedError as exc:
            return (
                jsonify(
                    {
                        "error": str(exc),
                        "code": "model_not_downloaded",
                        "model": model_key,
                    }
                ),
                409,
            )
        except ModelUnavailableError as exc:
            return jsonify({"error": str(exc)}), 409
        except (ImageDecodeError, ImageTooLargeError) as exc:
            return jsonify({"error": str(exc)}), 400

        with DATA_LOCK:
            out_rel = _plan_output_locked(rel)
            target = _export_path(out_rel)
            if target is None:
                return jsonify({"error": "مسیر خروجی نامعتبر است."}), 500

            fmt = "WEBP" if PurePosixPath(out_rel).suffix.lower() == ".webp" else "PNG"
            _save_pil_atomic(result, target, fmt)

            old = STATE.get(rel)
            old_output = old.get("output") if old else None
            if (
                old_output
                and old_output != out_rel
                and not _output_referenced_locked(old_output, exclude_source=rel)
            ):
                _remove_export_file_locked(old_output)

            stat = source.stat()
            STATE[rel] = {
                "status": "removed",
                "output": out_rel,
                "model": model_key,
                "source_mtime_ns": stat.st_mtime_ns,
                "source_size": stat.st_size,
                "updated_at": _now_iso(),
            }
            save_state_locked()
            return jsonify(
                {
                    "item": _serialize_locked(rel),
                    "counts": _counts_locked(),
                    "model": model_key,
                }
            )
    except Exception as exc:  # noqa: BLE001 - reported in the UI
        app.logger.exception("Background removal failed for %s", rel)
        message = f"{exc.__class__.__name__}: {exc}"[:800]
        return jsonify({"error": f"پردازش تصویر با خطا مواجه شد. {message}"}), 500
    finally:
        PROCESSING["path"] = None
        PROCESS_LOCK.release()


@app.post("/api/skip")
def api_skip():
    data = request.get_json(silent=True) or {}
    rel = data.get("path")
    if not isinstance(rel, str) or rel not in SOURCE_KEYS:
        return jsonify({"error": "تصویر انتخاب‌شده پیدا نشد."}), 404

    source = MEDIA_DIR / rel
    if not source.is_file():
        return jsonify({"error": "فایل تصویر پیدا نشد."}), 404

    try:
        with DATA_LOCK:
            target = _export_path(rel)
            if target is None:
                return jsonify({"error": "مسیر خروجی نامعتبر است."}), 500
            _copy_original_atomic(source, target)

            old = STATE.get(rel)
            old_output = old.get("output") if old else None
            if (
                old_output
                and old_output != rel
                and not _output_referenced_locked(old_output, exclude_source=rel)
            ):
                _remove_export_file_locked(old_output)

            stat = source.stat()
            STATE[rel] = {
                "status": "kept",
                "output": rel,
                "source_mtime_ns": stat.st_mtime_ns,
                "source_size": stat.st_size,
                "updated_at": _now_iso(),
            }
            save_state_locked()
            return jsonify(
                {
                    "item": _serialize_locked(rel),
                    "counts": _counts_locked(),
                }
            )
    except OSError as exc:
        app.logger.exception("Copy failed for %s", source)
        return jsonify({"error": f"کپی فایل با خطا مواجه شد: {exc}"}), 500


@app.post("/api/reset")
def api_reset():
    data = request.get_json(silent=True) or {}
    rel = data.get("path")
    if not isinstance(rel, str) or rel not in SOURCE_KEYS:
        return jsonify({"error": "تصویر انتخاب‌شده پیدا نشد."}), 404

    try:
        with DATA_LOCK:
            entry = STATE.pop(rel, None)
            if entry:
                output = entry.get("output", "")
                if output and not _output_referenced_locked(output):
                    _remove_export_file_locked(output)
            save_state_locked()
            return jsonify(
                {
                    "item": _serialize_locked(rel),
                    "counts": _counts_locked(),
                }
            )
    except OSError as exc:
        app.logger.exception("Reset failed for %s", rel)
        return jsonify({"error": f"تغییر وضعیت با خطا مواجه شد: {exc}"}), 500


@app.post("/api/bulk/start")
def api_bulk_start():
    global BULK, BULK_THREAD

    data = request.get_json(silent=True) or {}
    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        return jsonify({"error": "حداقل یک تصویر را انتخاب کنید."}), 400
    if len(raw_items) > 1000:
        return jsonify({"error": "تعداد تصاویر انتخاب‌شده بیش از حد مجاز است."}), 400

    prepared: list[dict] = []
    seen: set[str] = set()
    for raw in raw_items:
        if not isinstance(raw, dict):
            return jsonify({"error": "ساختار درخواست نامعتبر است."}), 400
        rel = raw.get("path")
        if not isinstance(rel, str) or rel not in SOURCE_KEYS:
            return jsonify({"error": "یکی از تصاویر انتخاب‌شده پیدا نشد."}), 404
        if rel in seen:
            return jsonify({"error": "تصویر تکراری در صف وجود دارد."}), 400
        seen.add(rel)

        action = raw.get("action", "remove")
        if action not in ("remove", "copy"):
            return jsonify({"error": "عملیات انتخاب‌شده نامعتبر است."}), 400

        model_key = None
        model_title = None
        if action == "remove":
            model_key = raw.get("model") or MODEL.default_model
            if not isinstance(model_key, str) or not is_known(model_key):
                return jsonify({"error": "مدل انتخاب‌شده پیدا نشد."}), 404
            info = MODEL.model_info(model_key)
            if not info.get("backend_available"):
                return (
                    jsonify(
                        {
                            "error": info.get("error")
                            or "این مدل در این سیستم قابل اجرا نیست.",
                            "code": "model_unavailable",
                            "model": model_key,
                        }
                    ),
                    409,
                )
            if not info.get("downloaded"):
                return (
                    jsonify(
                        {
                            "error": "مدل انتخاب‌شده دانلود نشده است.",
                            "code": "model_not_downloaded",
                            "model": model_key,
                            "model_title": info.get("title"),
                        }
                    ),
                    409,
                )
            model_title = info.get("title")

        pure = PurePosixPath(rel)
        parent = pure.parent.as_posix()
        prepared.append(
            {
                "path": rel,
                "name": pure.name,
                "dir": "" if parent == "." else parent,
                "action": action,
                "model": model_key,
                "model_title": model_title,
                "status": "pending",
                "output": None,
                "out_url": None,
                "src_url": _url_for("media", rel),
                "error": None,
            }
        )

    if not PROCESS_LOCK.acquire(blocking=False):
        return jsonify({"error": "یک پردازش دیگر در حال اجراست."}), 409

    job_id = uuid.uuid4().hex[:12]
    BULK_CANCEL.clear()
    options = _pipeline_options_from_payload(data)
    with BULK_LOCK:
        BULK = _empty_bulk_state()
        BULK.update(
            {
                "id": job_id,
                "state": "running",
                "total": len(prepared),
                "items": prepared,
                "started_at": _now_iso(),
            }
        )
        try:
            BULK_THREAD = threading.Thread(
                target=_bulk_worker,
                args=(job_id, options),
                name=f"bulk-{job_id}",
                daemon=True,
            )
            BULK_THREAD.start()
        except Exception as exc:  # noqa: BLE001
            BULK["state"] = "error"
            BULK["error"] = f"{exc.__class__.__name__}: {exc}"[:800]
            BULK["finished_at"] = _now_iso()
            PROCESS_LOCK.release()
            return jsonify({"error": "شروع صف ناموفق بود.", "job": _bulk_snapshot_locked()}), 500
        return jsonify({"job": _bulk_snapshot_locked()})


@app.get("/api/bulk/status")
def api_bulk_status():
    with BULK_LOCK:
        return jsonify({"job": _bulk_snapshot_locked()})


@app.post("/api/bulk/cancel")
def api_bulk_cancel():
    with BULK_LOCK:
        if BULK.get("state") == "running":
            BULK["cancel_requested"] = True
            BULK_CANCEL.set()
        return jsonify({"job": _bulk_snapshot_locked()})


@app.post("/api/model/retry")
def api_model_retry():
    data = request.get_json(silent=True) or {}
    key = data.get("model")
    if key is not None and (not isinstance(key, str) or not is_known(key)):
        return jsonify({"error": "مدل انتخاب‌شده پیدا نشد."}), 404
    info = MODEL.retry(key)
    return jsonify(
        {
            "model": MODEL.active_info(),
            "detail": info,
            "models": MODEL.list_models(),
        }
    )


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def bootstrap() -> None:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    load_state()
    with DATA_LOCK:
        refresh_sources_locked()


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive background remover")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the browser automatically",
    )
    parser.add_argument(
        "--model",
        default=MODEL.default_model,
        help="Default model key (env: BACKLESS_MODEL)",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.model != MODEL.default_model and is_known(args.model):
        try:
            MODEL.select_default(args.model, require_downloaded=False)
        except Exception as exc:  # noqa: BLE001
            app.logger.warning("Could not select model %s: %s", args.model, exc)

    bootstrap()

    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{display_host}:{args.port}"

    print()
    print("  Rembg Studio")
    print(f"  Media : {MEDIA_DIR}")
    print(f"  Export: {EXPORT_DIR}")
    print(f"  Model : {MODEL.default_model}")
    print(f"  Open  : {url}")
    print()

    MODEL.start_default()
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    app.run(host=args.host, port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
