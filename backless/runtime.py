"""Model loading, caching, device selection and ONNX inference."""

from __future__ import annotations

import gc
import importlib.util
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .config import Settings, get_settings
from .downloads import DownloadManager
from .errors import (
    ModelLoadError,
    ModelNotDownloadedError,
    ModelUnavailableError,
)
from .registry import MODEL_SPECS

logger = logging.getLogger(__name__)

# Keep numpy imports out of hot paths where possible, but both backends need it.
try:  # pragma: no cover - optional dependency at import time
    import onnxruntime as ort
except Exception:  # pragma: no cover
    ort = None  # type: ignore[assignment]

_RESAMPLE = {
    "lanczos": Image.Resampling.LANCZOS,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
}

_PRELOAD_LOCK = threading.Lock()
_CUDA_PRELOADED = False


def _preload_cuda_libs(_ort: Any) -> None:
    """Load CUDA/cuDNN wheels from site-packages before creating a CUDA session.

    onnxruntime-gpu 1.32+ probes CUDA 13 libraries lazily. When the NVIDIA
    libraries come from pip wheels (nvidia-* packages) rather than the system
    loader path, ORT's ``preload_dlls()`` registers them so CUDAExecutionProvider
    works without the user exporting LD_LIBRARY_PATH manually.
    """
    global _CUDA_PRELOADED
    if _CUDA_PRELOADED:
        return
    with _PRELOAD_LOCK:
        if _CUDA_PRELOADED:
            return
        _CUDA_PRELOADED = True
        preload = getattr(_ort, "preload_dlls", None)
        if callable(preload):
            try:
                preload()
            except Exception as exc:  # noqa: BLE001 - fallback is handled by ORT
                logger.warning("Could not preload CUDA libraries: %s", exc)


def preprocess_image(image: Image.Image, spec: Any) -> np.ndarray:
    """Convert an RGB PIL image into the NCHW float32 tensor a model expects."""
    size = spec.input_size
    rgb = image if image.mode == "RGB" else image.convert("RGB")
    resized = rgb.resize((size, size), _RESAMPLE.get(spec.resize_filter, Image.Resampling.LANCZOS))
    arr = np.asarray(resized, dtype=np.float32)
    if spec.normalize == "max_div":
        peak = float(arr.max())
        arr = arr / (peak if peak > 1e-6 else 1.0)
    else:
        arr = arr / 255.0
    mean = np.asarray(spec.mean, dtype=np.float32)
    std = np.asarray(spec.std, dtype=np.float32)
    if np.any(mean != 0.0) or np.any(std != 1.0):
        arr -= mean
        arr /= std
    arr = np.transpose(arr, (2, 0, 1))
    return np.ascontiguousarray(arr[None, ...], dtype=np.float32)


def postprocess_alpha(raw: np.ndarray, spec: Any) -> np.ndarray:
    """Turn a raw model output into a 2D float32 alpha map in [0, 1]."""
    arr = np.asarray(raw, dtype=np.float32)
    if arr.ndim == 4:
        arr = arr[0, 0]
    elif arr.ndim == 3:
        arr = arr[0]
    elif arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if spec.activation == "sigmoid":
        # Stable sigmoid; raw BiRefNet logits can reach +-100.
        arr = 1.0 / (1.0 + np.exp(-np.clip(arr, -60.0, 60.0)))
    if spec.postprocess == "minmax":
        lo = float(arr.min())
        hi = float(arr.max())
        arr = (arr - lo) / (hi - lo + 1e-8)
    return np.clip(arr, 0.0, 1.0).astype(np.float32, copy=False)


class _OnnxBackend:
    def __init__(self, spec: Any, path: Path, settings: Settings) -> None:
        if ort is None:
            raise ModelLoadError("onnxruntime نصب نیست.")
        import onnxruntime as _ort

        self.spec = spec
        self.path = path
        self.settings = settings
        self._run_lock = threading.Lock()

        so = _ort.SessionOptions()
        # Graph shape warnings are noisy for the exported models and do not
        # affect results.
        so.log_severity_level = 3
        so.graph_optimization_level = _ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.enable_cpu_mem_arena = bool(settings.cpu_mem_arena)
        if not settings.cpu_mem_arena:
            so.enable_mem_pattern = False
        if settings.intra_op_threads:
            so.intra_op_num_threads = settings.intra_op_threads

        if (
            settings.device != "cpu"
            and "CUDAExecutionProvider" in set(_ort.get_available_providers())
        ):
            _preload_cuda_libs(_ort)
        providers, requested_device = _onnx_providers(
            _ort, settings.device, settings.gpu_id
        )
        session_path = path
        if requested_device == "cuda" and getattr(spec, "cuda_fp32", False):
            try:
                from .onnx_convert import ensure_fp32_model

                session_path = ensure_fp32_model(path, settings.model_dir)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Could not prepare FP32 model for CUDA (%s); using CPU for %s",
                    exc,
                    spec.key,
                )
                requested_device = "cpu"
                providers = ["CPUExecutionProvider"]
                session_path = path
        try:
            session = _ort.InferenceSession(
                str(session_path), sess_options=so, providers=providers
            )
            active = list(session.get_providers())
            if requested_device == "cuda" and "CUDAExecutionProvider" not in active:
                raise RuntimeError("CUDAExecutionProvider fell back to CPU")
        except Exception as exc:
            if requested_device == "cuda":
                logger.warning(
                    "CUDA provider unavailable on GPU %s for %s (%s); falling back to CPU",
                    settings.gpu_id,
                    spec.key,
                    exc,
                )
                providers = ["CPUExecutionProvider"]
                session = _ort.InferenceSession(
                    str(path), sess_options=so, providers=providers
                )
                active = list(session.get_providers())
                session_path = path
            else:
                raise

        self.session = session
        self.path = session_path
        self.providers = active
        inputs = session.get_inputs()
        outputs = session.get_outputs()
        if not inputs or not outputs:
            raise ModelLoadError("مدل خروجی معتبری ندارد.")
        self.input_name = inputs[0].name
        self.output_name = outputs[0].name
        self.device = "cuda" if "CUDAExecutionProvider" in active else "cpu"

    def predict(self, image: Image.Image) -> np.ndarray:
        tensor = preprocess_image(image, self.spec)
        with self._run_lock:
            outputs = self.session.run([self.output_name], {self.input_name: tensor})
        raw = outputs[0]
        if not np.isfinite(raw).all():
            raise RuntimeError(
                f"Model {self.spec.key} returned non-finite values (NaN/Inf)."
            )
        return postprocess_alpha(raw, self.spec)

    def close(self) -> None:
        self.session = None
        gc.collect()


def _onnx_providers(
    _ort: Any, device: str, gpu_id: int = 0
) -> tuple[list[Any], str]:
    if device == "cpu":
        return ["CPUExecutionProvider"], "cpu"
    available = set(_ort.get_available_providers())
    if "CUDAExecutionProvider" in available:
        return (
            [
                ("CUDAExecutionProvider", {"device_id": int(gpu_id)}),
                "CPUExecutionProvider",
            ],
            "cuda",
        )
    if device == "cuda":
        logger.warning("CUDA requested but onnxruntime-gpu is not installed; using CPU")
    return ["CPUExecutionProvider"], "cpu"


def _extra_modules() -> tuple[str, ...]:
    return ("torch", "torchvision", "transformers", "timm", "einops", "kornia")


def extra_available(extra: str | None) -> tuple[bool, str | None]:
    """Check whether an optional backend's Python packages are importable."""
    if not extra:
        return True, None
    if extra == "hr":
        missing = [m for m in _extra_modules() if importlib.util.find_spec(m) is None]
        if missing:
            return (
                False,
                "افزونهٔ PyTorch نصب نیست؛ برای فعال‌سازی مدل‌های HR "
                "دستور `uv pip install -e '.[hr]'` را اجرا کنید.",
            )
        return True, None
    return False, f"افزونهٔ ناشناخته: {extra}"


class _TorchBiRefNetBackend:
    """Optional PyTorch/transformers backend for BiRefNet HR checkpoints."""

    def __init__(self, spec: Any, directory: Path, settings: Settings) -> None:
        available, error = extra_available(spec.requires_extra)
        if not available:
            raise ModelUnavailableError(error or "افزونهٔ اختیاری نصب نیست.")
        import torch
        from transformers import AutoModelForImageSegmentation

        self.spec = spec
        self.settings = settings
        self._run_lock = threading.Lock()
        self._torch = torch

        use_cuda = settings.device != "cpu" and torch.cuda.is_available()
        if use_cuda:
            device_count = torch.cuda.device_count()
            if settings.gpu_id >= device_count:
                logger.warning(
                    "GPU %s requested but only %s CUDA device(s) available; using CPU",
                    settings.gpu_id,
                    device_count,
                )
                use_cuda = False
            else:
                torch.cuda.set_device(settings.gpu_id)
        elif settings.device == "cuda":
            logger.warning("CUDA requested but PyTorch CUDA is unavailable; using CPU")
        self.device = "cuda" if use_cuda else "cpu"
        self.torch_device = (
            torch.device("cuda", settings.gpu_id)
            if use_cuda
            else torch.device("cpu")
        )
        try:
            model = AutoModelForImageSegmentation.from_pretrained(
                str(directory),
                trust_remote_code=True,
                local_files_only=True,
            )
        except Exception as exc:
            raise ModelLoadError(f"بارگذاری مدل PyTorch ناموفق بود: {exc}") from exc
        model.to(self.torch_device)
        if not use_cuda:
            # Checkpoints are stored in fp16; CPU convolutions are much more
            # reliable (and often faster) in fp32.
            model.to(dtype=torch.float32)
        elif next(model.parameters()).dtype != torch.float32:
            model.to(dtype=torch.float16)
        model.eval()
        self.model = model
        self._model_dtype = next(model.parameters()).dtype
        self.providers = (
            [f"PyTorch CUDA:{settings.gpu_id}"] if use_cuda else ["PyTorch CPU"]
        )

    def predict(self, image: Image.Image) -> np.ndarray:
        torch = self._torch
        size = self.settings.hr_input_size or self.spec.input_size
        rgb = image.convert("RGB")
        resized = rgb.resize((size, size), Image.Resampling.LANCZOS)
        arr = np.asarray(resized, dtype=np.float32) / 255.0
        arr = (arr - np.asarray(self.spec.mean, dtype=np.float32)) / np.asarray(
            self.spec.std, dtype=np.float32
        )
        tensor = torch.from_numpy(np.ascontiguousarray(np.transpose(arr, (2, 0, 1))))
        tensor = tensor.unsqueeze(0).to(self.torch_device, dtype=self._model_dtype)
        with self._run_lock:
            with torch.inference_mode():
                raw = self.model(tensor)[-1]
                alpha = torch.sigmoid(raw).squeeze().detach().float().cpu().numpy()
        return np.clip(alpha, 0.0, 1.0).astype(np.float32)

    def close(self) -> None:
        self.model = None
        gc.collect()
        try:
            if self.device == "cuda":
                self._torch.cuda.empty_cache()
        except Exception:
            pass


@dataclass
class _SessionEntry:
    backend: Any
    in_use: int = 0
    loaded_at: float = field(default_factory=time.time)


class ModelService:
    """Owns downloaded-model state, cached inference backends and selection."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.downloads = DownloadManager(self.settings)
        from .config import DEFAULT_MODEL_KEY

        default_key = self.settings.default_model
        if default_key not in MODEL_SPECS:
            logger.warning(
                "Unknown BACKLESS_MODEL=%s; using %s", default_key, DEFAULT_MODEL_KEY
            )
            default_key = DEFAULT_MODEL_KEY
        self.default_model = default_key
        self._lock = threading.RLock()
        self._entries: "OrderedDict[str, _SessionEntry]" = OrderedDict()
        self._load_states: dict[str, dict] = {}
        self._load_locks: dict[str, threading.Lock] = {}
        self._async_started: set[str] = set()

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def _extra_info(self, spec: Any) -> tuple[bool, str | None]:
        return extra_available(spec.requires_extra)

    def model_info(self, key: str) -> dict:
        from .registry import get_spec

        spec = get_spec(key)
        dl = self.downloads.status(spec)
        with self._lock:
            load = self._load_states.get(key, {})
            entry = self._entries.get(key)
        load_state = load.get("state")
        load_error = load.get("error")
        backend_ok, extra_error = self._extra_info(spec)
        downloaded = bool(dl.get("downloaded"))
        if entry is not None:
            providers = list(entry.backend.providers)
            device = entry.backend.device
        else:
            providers = []
            device = None

        if not backend_ok:
            state = "unsupported"
            error = extra_error
        elif dl["download_state"] == "downloading":
            state = "downloading"
            error = None
        elif dl["download_state"] == "error":
            state = "error"
            error = dl.get("download_error")
        elif load_state == "error":
            state = "error"
            error = load_error
        elif load_state == "loading":
            state = "loading"
            error = None
        elif entry is not None:
            state = "ready"
            error = None
        elif downloaded:
            state = "downloaded"
            error = None
        else:
            state = "not_downloaded"
            error = None

        info = spec.to_public_dict(default_model=self.default_model)
        info.update(
            {
                "state": state,
                "error": error,
                "backend_available": backend_ok,
                "downloaded": downloaded,
                "downloaded_bytes": dl.get("downloaded_bytes", 0),
                "total_bytes": dl.get("total_bytes") or spec.total_size_bytes,
                "progress": dl.get("progress", 0.0),
                "download_state": dl["download_state"],
                "download_error": dl.get("download_error"),
                "load_error": load_error,
                "local_path": dl.get("local_path"),
                "loaded": entry is not None,
                "providers": providers,
                "device": device,
                "is_default": key == self.default_model,
            }
        )
        return info

    def list_models(self) -> list[dict]:
        return [self.model_info(spec.key) for spec in MODEL_SPECS.values()]

    def active_info(self) -> dict:
        """Backward-compatible shape for the existing single-model status API."""
        info = self.model_info(self.default_model)
        legacy_state = {
            "downloading": "loading",
            "loading": "loading",
            "unsupported": "error",
            "error": "error",
            "downloaded": "idle",
            "not_downloaded": "idle",
            "ready": "ready",
        }.get(info["state"], "loading")
        return {
            "state": legacy_state,
            "phase": info["state"],
            "error": info.get("error"),
            "model": self.default_model,
            "title": info.get("title", self.default_model),
            "progress": info.get("progress", 0.0),
            "downloaded_bytes": info.get("downloaded_bytes", 0),
            "total_bytes": info.get("total_bytes", 0),
            "providers": info.get("providers", []),
            "device": info.get("device"),
        }

    def device_summary(self) -> dict:
        available = list(ort.get_available_providers()) if ort is not None else []
        cuda_available = "CUDAExecutionProvider" in available
        torch_available = importlib.util.find_spec("torch") is not None
        return {
            "onnxruntime_providers": available,
            "cuda_provider": cuda_available,
            "torch_installed": torch_available,
            "requested_device": self.settings.device,
            "gpu_id": self.settings.gpu_id,
        }

    # ------------------------------------------------------------------
    # Selection and background loading
    # ------------------------------------------------------------------

    def select_default(self, key: str, *, require_downloaded: bool = True) -> dict:
        from .registry import get_spec

        spec = get_spec(key)
        backend_ok, extra_error = self._extra_info(spec)
        if not backend_ok:
            raise ModelUnavailableError(extra_error or "این مدل در این سیستم اجرا نمی‌شود.")
        if not self.downloads.is_downloaded(spec) and require_downloaded:
            raise ModelNotDownloadedError(key)
        with self._lock:
            self.default_model = key
        self.ensure_ready_async(key, download_if_missing=not require_downloaded)
        return self.model_info(key)

    def ensure_ready_async(self, key: str, *, download_if_missing: bool = False) -> None:
        from .registry import get_spec

        spec = get_spec(key)
        backend_ok, _ = self._extra_info(spec)
        if not backend_ok:
            return
        with self._lock:
            if key in self._entries:
                return
        if self.downloads.is_downloaded(spec):
            self._start_loader_thread(key)
            return
        if download_if_missing:
            self.downloads.start(spec)
            self._start_loader_thread(key)

    def _start_loader_thread(self, key: str) -> None:
        with self._lock:
            if key in self._async_started:
                return
            self._async_started.add(key)
            # Publish the loading state before the thread is scheduled so the
            # UI poller observes it immediately and keeps polling.
            current = self._load_states.get(key, {})
            if current.get("state") not in ("ready", "error"):
                self._load_states[key] = {"state": "loading", "error": None}
        threading.Thread(
            target=self._loader_worker,
            args=(key,),
            name=f"model-loader-{key}",
            daemon=True,
        ).start()

    def _loader_worker(self, key: str) -> None:
        from .registry import get_spec

        spec = get_spec(key)
        try:
            # If a download is in flight, wait for it before loading.
            while not self.downloads.is_downloaded(spec):
                status = self.downloads.status(spec)
                if status["download_state"] in ("error", "not_downloaded"):
                    return
                time.sleep(0.4)
            self.get_backend(key)
        except Exception:  # noqa: BLE001 - state is recorded by get_backend
            logger.exception("Background load failed for %s", key)
        finally:
            with self._lock:
                self._async_started.discard(key)
                state = self._load_states.get(key, {})
                if state.get("state") == "loading" and key not in self._entries:
                    self._load_states[key] = {
                        "state": "error",
                        "error": "بارگذاری مدل کامل نشد.",
                    }

    def retry(self, key: str | None = None) -> dict:
        from .registry import get_spec

        key = key or self.default_model
        spec = get_spec(key)
        with self._lock:
            self._load_states.pop(key, None)
        if not self.downloads.is_downloaded(spec):
            self.downloads.start(spec)
            self._start_loader_thread(key)
        else:
            self.ensure_ready_async(key)
        return self.model_info(key)

    def start_default(self) -> None:
        self.ensure_ready_async(self.default_model, download_if_missing=True)

    # ------------------------------------------------------------------
    # Backend loading / cache
    # ------------------------------------------------------------------

    def get_backend(self, key: str) -> Any:
        from .registry import get_spec

        spec = get_spec(key)
        backend_ok, extra_error = self._extra_info(spec)
        if not backend_ok:
            raise ModelUnavailableError(extra_error or "این مدل در این سیستم اجرا نمی‌شود.")
        path = self.downloads.local_path(spec)
        if path is None:
            raise ModelNotDownloadedError(key)

        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
                return entry.backend

        load_lock = self._get_load_lock(key)
        with load_lock:
            with self._lock:
                entry = self._entries.get(key)
                if entry is not None:
                    self._entries.move_to_end(key)
                    return entry.backend
                self._load_states[key] = {"state": "loading", "error": None}

            started = time.time()
            try:
                backend = self._create_backend(spec, path)
            except Exception as exc:  # noqa: BLE001
                message = f"{exc.__class__.__name__}: {exc}"[:800]
                logger.exception("Could not load model %s", key)
                with self._lock:
                    self._load_states[key] = {"state": "error", "error": message}
                raise ModelLoadError(message) from exc

            with self._lock:
                self._entries[key] = _SessionEntry(backend=backend)
                self._entries.move_to_end(key)
                self._load_states[key] = {"state": "ready", "error": None}
                evict = self._select_evictions_locked(keep=key)
            for old_key in evict:
                self._evict(old_key)
            logger.info(
                "Loaded model %s from %s in %.2fs on %s (%s)",
                key,
                path,
                time.time() - started,
                backend.device,
                ",".join(backend.providers),
            )
            return backend

    def _get_load_lock(self, key: str) -> threading.Lock:
        with self._lock:
            lock = self._load_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._load_locks[key] = lock
            return lock

    def _create_backend(self, spec: Any, path: Path) -> Any:
        if spec.backend == "onnx":
            return _OnnxBackend(spec, path, self.settings)
        if spec.backend == "torch_birefnet":
            return _TorchBiRefNetBackend(spec, path, self.settings)
        raise ModelUnavailableError(f"پشتیبان ناشناخته: {spec.backend}")

    def _select_evictions_locked(self, *, keep: str) -> list[str]:
        limit = max(1, self.settings.max_cached_models)
        candidates = [
            key
            for key in self._entries
            if key != keep and self._entries[key].in_use == 0
        ]
        evict: list[str] = []
        remaining = len(self._entries)
        while remaining > limit and candidates:
            evict.append(candidates.pop(0))
            remaining -= 1
        return evict

    def _evict(self, key: str) -> None:
        with self._lock:
            entry = self._entries.pop(key, None)
            if entry is None:
                return
            self._load_states[key] = {"state": "downloaded", "error": None}
        logger.info("Evicting model %s from cache", key)
        try:
            entry.backend.close()
        except Exception:
            logger.exception("Error closing backend %s", key)
        gc.collect()

    def predict(self, key: str, image: Image.Image) -> np.ndarray:
        backend = self.get_backend(key)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                entry.in_use += 1
        try:
            return backend.predict(image)
        finally:
            with self._lock:
                entry = self._entries.get(key)
                if entry is not None and entry.in_use > 0:
                    entry.in_use -= 1

    def unload(self, key: str) -> None:
        with self._lock:
            entry = self._entries.pop(key, None)
            if entry is not None:
                self._load_states[key] = {"state": "downloaded", "error": None}
        if entry is None:
            return
        logger.info("Unloading model %s from memory", key)
        try:
            entry.backend.close()
        except Exception:
            logger.exception("Error closing backend %s", key)
        gc.collect()

    def unload_all(self) -> None:
        """Close every cached backend and release device memory."""
        with self._lock:
            keys = list(self._entries.keys())
            entries = [self._entries[key] for key in keys]
            self._entries.clear()
            for key in keys:
                self._load_states[key] = {"state": "downloaded", "error": None}
        for key, entry in zip(keys, entries):
            logger.info("Unloading model %s from memory", key)
            try:
                entry.backend.close()
            except Exception:
                logger.exception("Error closing backend %s", key)
        gc.collect()
