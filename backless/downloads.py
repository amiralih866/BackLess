"""Background model downloads with progress reporting.

Downloads are streamed to ``*.part`` files, resumed with HTTP Range when
possible, verified against the checksum advertised in the registry and moved
into place atomically.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .registry import ModelSpec

logger = logging.getLogger(__name__)

_CHUNK = 1024 * 1024
_USER_AGENT = "Backless/1.0 (+local background remover)"


def _candidate_urls(url: str) -> list[str]:
    """HuggingFace URLs get a mirror fallback for networks with flaky TLS."""
    candidates = [url]
    if "://huggingface.co/" in url:
        candidates.append(url.replace("://huggingface.co/", "://hf-mirror.com/"))
    return candidates


class DownloadError(RuntimeError):
    pass


@dataclass
class _DownloadState:
    state: str = "not_downloaded"  # not_downloaded | downloading | downloaded | error
    error: str | None = None
    downloaded_bytes: int = 0
    total_bytes: int = 0
    started_at: float | None = None
    finished_at: float | None = None
    thread: threading.Thread | None = field(default=None, repr=False)


class DownloadManager:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model_dir = Path(settings.model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._states: dict[str, _DownloadState] = {}

    # ------------------------------------------------------------------
    # Paths and presence checks
    # ------------------------------------------------------------------

    def target_path(self, spec: ModelSpec) -> Path:
        if spec.files:
            return self.model_dir / spec.key
        return self.model_dir / spec.storage_name

    def legacy_path(self, spec: ModelSpec) -> Path | None:
        for pattern in spec.legacy_paths:
            candidate = Path(os.path.expanduser(pattern))
            if candidate.is_file() and candidate.stat().st_size > 0:
                return candidate
        return None

    def local_path(self, spec: ModelSpec) -> Path | None:
        """Return the usable local model path, if present."""
        target = self.target_path(spec)
        if spec.files:
            complete = all((target / rel).is_file() for rel, _, _ in spec.files)
            return target if complete else None
        if target.is_file() and target.stat().st_size > 0:
            return target
        return self.legacy_path(spec)

    def is_downloaded(self, spec: ModelSpec) -> bool:
        return self.local_path(spec) is not None

    # ------------------------------------------------------------------
    # Public status API
    # ------------------------------------------------------------------

    def _file_progress(self, spec: ModelSpec) -> tuple[int, int]:
        if spec.files:
            target = self.target_path(spec)
            current = 0
            total = 0
            for rel, _, size in spec.files:
                total += size
                fpath = target / rel
                part = target / (rel + ".part")
                if fpath.is_file():
                    current += fpath.stat().st_size
                elif part.is_file():
                    current += part.stat().st_size
            return current, total or spec.total_size_bytes
        target = self.target_path(spec)
        part = Path(str(target) + ".part")
        size = spec.total_size_bytes or 0
        if target.is_file():
            return target.stat().st_size, size or target.stat().st_size
        if part.is_file():
            return part.stat().st_size, size
        return 0, size

    def status(self, spec: ModelSpec) -> dict:
        with self._lock:
            entry = self._states.get(spec.key)
            downloading = entry is not None and entry.state == "downloading"
            error = entry.error if entry is not None and entry.state == "error" else None

        if self.is_downloaded(spec):
            path = self.local_path(spec)
            return {
                "download_state": "downloaded",
                "downloaded": True,
                "progress": 100.0,
                "downloaded_bytes": spec.total_size_bytes
                or (path.stat().st_size if path and path.is_file() else 0),
                "total_bytes": spec.total_size_bytes,
                "download_error": None,
                "local_path": str(path) if path else None,
            }
        if downloading:
            current, total = self._file_progress(spec)
            progress = round(min(100.0, (current / total) * 100.0), 1) if total else 0.0
            return {
                "download_state": "downloading",
                "downloaded": False,
                "progress": progress,
                "downloaded_bytes": current,
                "total_bytes": total or spec.total_size_bytes,
                "download_error": None,
                "local_path": None,
            }
        current, total = self._file_progress(spec)
        return {
            "download_state": "error" if error else "not_downloaded",
            "downloaded": False,
            "progress": 0.0,
            "downloaded_bytes": current,
            "total_bytes": total or spec.total_size_bytes,
            "download_error": error,
            "local_path": None,
        }

    def start(self, spec: ModelSpec) -> dict:
        """Start a background download if needed; idempotent."""
        with self._lock:
            if self.is_downloaded(spec):
                return self.status(spec)
            entry = self._states.setdefault(spec.key, _DownloadState())
            if entry.state == "downloading":
                return self.status(spec)
            if entry.state == "error":
                # explicit retry clears the previous error
                entry.error = None
            entry.state = "downloading"
            entry.started_at = time.time()
            entry.finished_at = None
            entry.error = None
            entry.thread = threading.Thread(
                target=self._run_download,
                args=(spec,),
                name=f"model-download-{spec.key}",
                daemon=True,
            )
            entry.thread.start()
        return self.status(spec)

    # ------------------------------------------------------------------
    # Download implementation
    # ------------------------------------------------------------------

    def _run_download(self, spec: ModelSpec) -> None:
        try:
            if spec.files:
                self._download_files(spec)
            else:
                self._download_single(spec)
        except Exception as exc:  # noqa: BLE001 - surfaced in UI
            logger.exception("Model download failed for %s", spec.key)
            with self._lock:
                entry = self._states[spec.key]
                entry.state = "error"
                entry.error = f"{exc.__class__.__name__}: {exc}"[:600]
                entry.finished_at = time.time()
            return

        with self._lock:
            entry = self._states[spec.key]
            entry.state = "downloaded"
            entry.error = None
            entry.finished_at = time.time()
        logger.info("Model %s is ready in %s", spec.key, self.target_path(spec))

    def _download_files(self, spec: ModelSpec) -> None:
        target = self.target_path(spec)
        target.mkdir(parents=True, exist_ok=True)
        for rel, url, expected_size in spec.files:
            dest = target / rel
            if dest.is_file() and (not expected_size or dest.stat().st_size == expected_size):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            self._stream_to_file(
                url,
                dest,
                expected_size=expected_size if expected_size > 0 else None,
            )

    def _download_single(self, spec: ModelSpec) -> None:
        target = self.target_path(spec)
        target.parent.mkdir(parents=True, exist_ok=True)
        self._stream_to_file(
            spec.url,
            target,
            expected_size=spec.total_size_bytes or None,
            md5=spec.md5,
            sha256=spec.sha256,
        )

    def _stream_to_file(
        self,
        url: str,
        dest: Path,
        *,
        expected_size: int | None = None,
        md5: str | None = None,
        sha256: str | None = None,
    ) -> None:
        part = Path(str(dest) + ".part")
        if dest.is_file() and expected_size and dest.stat().st_size == expected_size:
            if self._verify_checksum(dest, md5=md5, sha256=sha256):
                return

        candidates = _candidate_urls(url)
        last_error: Exception | None = None
        attempt = 0
        while attempt < 8:
            attempt += 1
            current_url = candidates[(attempt - 1) % len(candidates)]
            try:
                self._download_once(current_url, part, expected_size=expected_size)
                actual = part.stat().st_size
                if expected_size and actual != expected_size:
                    raise DownloadError(
                        f"incomplete download: got {actual} of {expected_size} bytes"
                    )
                if md5 or sha256:
                    if not self._verify_checksum(part, md5=md5, sha256=sha256):
                        # A corrupted part file cannot be resumed reliably.
                        try:
                            part.unlink()
                        except OSError:
                            pass
                        raise DownloadError("checksum mismatch")
                os.replace(part, dest)
                return
            except Exception as exc:  # noqa: BLE001 - retried below
                last_error = exc
                logger.warning(
                    "Download attempt %s/8 failed for %s: %s",
                    attempt,
                    current_url,
                    exc,
                )
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (
                    400,
                    401,
                    403,
                    404,
                ):
                    break
                if isinstance(exc, DownloadError) and "checksum" in str(exc):
                    break
                time.sleep(min(attempt, 4))
        raise DownloadError(str(last_error) if last_error else "download failed")

    def _download_once(self, url: str, part: Path, *, expected_size: int | None) -> None:
        part.parent.mkdir(parents=True, exist_ok=True)
        resume_from = part.stat().st_size if part.is_file() else 0
        if expected_size and resume_from >= expected_size:
            return
        headers = {"User-Agent": _USER_AGENT}
        if resume_from > 0:
            headers["Range"] = f"bytes={resume_from}-"
        request = urllib.request.Request(url, headers=headers)
        mode = "ab" if resume_from > 0 else "wb"
        with urllib.request.urlopen(request, timeout=30) as response:
            status = getattr(response, "status", 200)
            if resume_from > 0 and status != 206:
                # Server ignored Range; start over.
                mode = "wb"
            content_type = response.headers.get("Content-Type", "")
            if "text/html" in content_type:
                raise DownloadError("unexpected HTML response (login/gate page?)")
            with open(part, mode) as handle:
                while True:
                    chunk = response.read(_CHUNK)
                    if not chunk:
                        break
                    handle.write(chunk)

    @staticmethod
    def _verify_checksum(path: Path, *, md5: str | None, sha256: str | None) -> bool:
        if not md5 and not sha256:
            return True
        hashes = {}
        if md5:
            hashes["md5"] = hashlib.md5()
        if sha256:
            hashes["sha256"] = hashlib.sha256()
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(_CHUNK)
                if not chunk:
                    break
                for digest in hashes.values():
                    digest.update(chunk)
        if md5 and hashes["md5"].hexdigest().lower() != md5.lower():
            return False
        if sha256 and hashes["sha256"].hexdigest().lower() != sha256.lower():
            return False
        return True
