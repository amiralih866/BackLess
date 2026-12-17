"""Runtime configuration for the background-removal engine.

All values can be overridden with environment variables so the Flask app,
benchmark CLI and tests share the same settings without touching code.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# The default model is selected from the benchmark results; BEN2 is the
# quality/speed sweet spot for this app (see benchmark/results/report.md).
DEFAULT_MODEL_KEY = "ben2"


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


def _env_int(name: str, default: int, *, minimum: int | None = None) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    if minimum is not None and value < minimum:
        return minimum
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "y"}


def _env_choice(name: str, default: str, choices: set[str]) -> str:
    raw = os.environ.get(name, "").strip().lower()
    return raw if raw in choices else default


@dataclass(frozen=True)
class Settings:
    """Immutable snapshot of the engine configuration."""

    model_dir: Path = field(
        default_factory=lambda: Path(
            os.path.expanduser(
                _env_str("BACKLESS_MODEL_DIR", "~/.backless/models")
            )
        )
    )
    default_model: str = field(
        default_factory=lambda: _env_str("BACKLESS_MODEL", DEFAULT_MODEL_KEY)
    )
    # auto | cpu | cuda
    device: str = field(
        default_factory=lambda: _env_choice(
            "BACKLESS_DEVICE", "auto", {"auto", "cpu", "cuda", "gpu"}
        )
    )
    # Physical CUDA GPU index (as reported by `nvidia-smi -L`).
    gpu_id: int = field(
        default_factory=lambda: _env_int("BACKLESS_GPU_ID", 0, minimum=0)
    )
    # Large models can use several GB of RAM. One cached session is the safe
    # default; raise it if the machine has plenty of memory.
    max_cached_models: int = field(
        default_factory=lambda: _env_int("BACKLESS_MAX_CACHED_MODELS", 1, minimum=1)
    )
    max_image_pixels: int = field(
        default_factory=lambda: _env_int(
            "BACKLESS_MAX_PIXELS", 100_000_000, minimum=1_000_000
        )
    )
    intra_op_threads: int = field(
        default_factory=lambda: _env_int("BACKLESS_THREADS", 0, minimum=0)
    )
    # ONNX Runtime's CPU arena keeps peak allocations alive between requests.
    # Disabling it trades a little speed for a large drop in resident memory.
    cpu_mem_arena: bool = field(
        default_factory=lambda: _env_bool("BACKLESS_CPU_MEM_ARENA", False)
    )
    # Advanced post-processing (defaults are set from benchmark findings).
    edge_refine: str = field(
        default_factory=lambda: _env_choice(
            "BACKLESS_EDGE_REFINE", "auto", {"off", "auto", "on"}
        )
    )
    matting: bool = field(
        default_factory=lambda: _env_bool("BACKLESS_MATTING", False)
    )
    decontaminate: str = field(
        default_factory=lambda: _env_choice(
            "BACKLESS_DECONTAMINATE", "auto", {"off", "auto", "on"}
        )
    )
    high_res: str = field(
        default_factory=lambda: _env_choice(
            "BACKLESS_HIGH_RES", "off", {"off", "auto", "on"}
        )
    )
    high_res_min_pixels: int = field(
        default_factory=lambda: _env_int(
            "BACKLESS_HIGH_RES_MIN_PIXELS", 3_000_000, minimum=1_000_000
        )
    )
    high_res_tile_size: int = field(
        default_factory=lambda: _env_int(
            "BACKLESS_TILE_SIZE", 1024, minimum=256
        )
    )
    high_res_overlap: int = field(
        default_factory=lambda: _env_int("BACKLESS_TILE_OVERLAP", 128, minimum=0)
    )
    high_res_max_tiles: int = field(
        default_factory=lambda: _env_int("BACKLESS_MAX_TILES", 16, minimum=1)
    )
    # BiRefNet HR models were trained at 2048x2048. 1024 is the safe CPU
    # default; set BACKLESS_HR_INPUT_SIZE=2048 for maximum quality (slow).
    hr_input_size: int = field(
        default_factory=lambda: _env_int(
            "BACKLESS_HR_INPUT_SIZE", 1024, minimum=256
        )
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Clear the cached settings (used by tests)."""
    get_settings.cache_clear()
