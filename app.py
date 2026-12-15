"""Interactive background-removal review app.

Walks through every image under ./media, asks the user whether the background
should be removed, and writes results into ./export using the same directory
tree. Images the user skips are copied to ./export unchanged.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import threading
import webbrowser
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError

BASE_DIR = Path(__file__).resolve().parent
MEDIA_DIR = BASE_DIR / "media"
EXPORT_DIR = BASE_DIR / "export"
STATE_FILE = BASE_DIR / ".rembg_state.json"

MODEL_NAME = "isnet-general-use"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

DATA_LOCK = threading.RLock()
PROCESS_LOCK = threading.Lock()
PROCESSING: dict[str, str | None] = {"path": None}

STATE: dict[str, dict] = {}
SOURCES: list[Path] = []
SOURCE_KEYS: set[str] = set()


# ---------------------------------------------------------------------------
# Model loading
# ---------------------------------------------------------------------------


class ModelManager:
    """Loads the rembg session in a background thread so the UI stays usable."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._state = "idle"  # idle | loading | ready | error
        self._error: str | None = None
        self._session = None
        self._done = threading.Event()

    def start(self) -> None:
        with self._load_lock:
            with self._lock:
                if self._state in ("loading", "ready"):
                    return
                self._state = "loading"
                self._error = None
                self._done.clear()
            threading.Thread(
                target=self._load,
                name="rembg-model-loader",
                daemon=True,
            ).start()

    def retry(self) -> None:
        with self._lock:
            if self._state != "error":
                return
            self._state = "idle"
            self._error = None
        self.start()

    def _load(self) -> None:
        try:
            from rembg import new_session

            session = new_session(
                self.name,
                providers=["CPUExecutionProvider"],
            )
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            app.logger.exception("Could not initialize the rembg model")
            with self._lock:
                self._state = "error"
                self._error = f"{exc.__class__.__name__}: {exc}"
            self._done.set()
            return

        with self._lock:
            self._session = session
            self._state = "ready"
            self._error = None
        self._done.set()

    def get_session(self):
        self.start()
        self._done.wait()
        with self._lock:
            if self._state == "ready" and self._session is not None:
                return self._session
            raise RuntimeError(self._error or "مدل حذف پس‌زمینه آماده نیست.")

    def info(self) -> dict:
        with self._lock:
            return {
                "state": self._state,
                "error": self._error,
                "model": self.name,
            }


MODEL = ModelManager(MODEL_NAME)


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
    return {
        "path": source_key,
        "name": pure.name,
        "dir": "" if parent == "." else parent,
        "status": item.get("status") if item else "pending",
        "output": output,
        "src_url": _url_for("media", source_key),
        "out_url": _url_for("export", output) if output else None,
        "updated_at": item.get("updated_at") if item else None,
    }


def _state_payload_locked() -> dict:
    return {
        "items": [_serialize_locked(rel.as_posix()) for rel in SOURCES],
        "counts": _counts_locked(),
        "model": MODEL.info(),
        "media_dir": str(MEDIA_DIR),
        "export_dir": str(EXPORT_DIR),
        "supported_extensions": sorted(IMAGE_EXTS),
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/")
def index():
    MODEL.start()
    return render_template("index.html", model_name=MODEL_NAME)


@app.get("/media/<path:rel>")
def serve_media(rel: str):
    return send_from_directory(MEDIA_DIR, rel, max_age=0)


@app.get("/export/<path:rel>")
def serve_export(rel: str):
    return send_from_directory(EXPORT_DIR, rel, max_age=0)


@app.get("/api/state")
def api_state():
    MODEL.start()
    with DATA_LOCK:
        return jsonify(_state_payload_locked())


@app.get("/api/status")
def api_status():
    with DATA_LOCK:
        return jsonify(
            {
                "counts": _counts_locked(),
                "model": MODEL.info(),
                "processing": PROCESSING["path"],
            }
        )


@app.post("/api/rescan")
def api_rescan():
    with DATA_LOCK:
        refresh_sources_locked()
        return jsonify(_state_payload_locked())


@app.post("/api/process")
def api_process():
    data = request.get_json(silent=True) or {}
    rel = data.get("path")
    if not isinstance(rel, str) or rel not in SOURCE_KEYS:
        return jsonify({"error": "تصویر انتخاب‌شده پیدا نشد."}), 404

    if not PROCESS_LOCK.acquire(blocking=False):
        return jsonify({"error": "یک تصویر دیگر در حال پردازش است."}), 409

    PROCESSING["path"] = rel
    try:
        session = MODEL.get_session()
        source = MEDIA_DIR / rel

        try:
            with Image.open(source) as opened:
                image = ImageOps.exif_transpose(opened)
                image.load()
        except (UnidentifiedImageError, OSError) as exc:
            app.logger.warning("Cannot read image %s: %s", source, exc)
            return jsonify({"error": "فایل تصویر قابل خواندن نیست."}), 400

        from rembg import remove

        result = remove(image, session=session)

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


@app.post("/api/model/retry")
def api_model_retry():
    MODEL.retry()
    return jsonify({"model": MODEL.info()})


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
    args = parser.parse_args()

    bootstrap()

    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{display_host}:{args.port}"

    print()
    print("  Rembg Studio")
    print(f"  Media : {MEDIA_DIR}")
    print(f"  Export: {EXPORT_DIR}")
    print(f"  Open  : {url}")
    print()

    MODEL.start()
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    app.run(host=args.host, port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
