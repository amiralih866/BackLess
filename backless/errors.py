"""Domain errors raised by the backless engine."""

from __future__ import annotations


class BacklessError(Exception):
    """Base class for expected, user-reportable failures."""


class ImageDecodeError(BacklessError):
    """The source file is missing, corrupted or not a supported image."""


class ImageTooLargeError(BacklessError):
    """The decoded image exceeds the configured pixel budget."""


class ModelNotDownloadedError(BacklessError):
    """The requested model is not present in the local cache yet."""

    def __init__(self, model_key: str) -> None:
        self.model_key = model_key
        super().__init__(f"مدل «{model_key}» هنوز دانلود نشده است.")


class ModelUnavailableError(BacklessError):
    """The requested model key is unknown or its backend cannot run here."""


class ModelLoadError(BacklessError):
    """Loading or initialising a model failed."""
