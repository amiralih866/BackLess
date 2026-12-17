"""Backless background-removal engine.

A small modular runtime around ONNX (and an optional PyTorch backend) that
replaces the old single-model rembg integration while keeping the web app's
API and behaviour intact.
"""

from .config import Settings, get_settings
from .errors import (
    BacklessError,
    ImageDecodeError,
    ImageTooLargeError,
    ModelNotDownloadedError,
    ModelUnavailableError,
)
from .pipeline import PipelineOptions, load_image, remove_background

__all__ = [
    "BacklessError",
    "ImageDecodeError",
    "ImageTooLargeError",
    "ModelNotDownloadedError",
    "ModelUnavailableError",
    "PipelineOptions",
    "Settings",
    "get_settings",
    "load_image",
    "remove_background",
]
