"""Save clean or tracked frames as JPG/PNG images."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .file_manager import PHOTO_EXTENSIONS, new_photo_path

_JPEG_EXTENSIONS = frozenset({"jpg", "jpeg"})


def save_photo(
    frame: np.ndarray,
    tracked: bool = False,
    extension: str = "jpg",
    quality: int = 95,
) -> Path:
    """Write *frame* to ``output/photos`` and return the saved path.

    ``tracked`` only controls the filename prefix (``tracked_`` versus
    ``original_``); the caller decides whether *frame* is clean or annotated.
    """
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        raise ValueError("Cannot save an empty frame")
    if frame.ndim not in (2, 3):
        raise ValueError(f"Unsupported frame shape: {frame.shape}")
    if not isinstance(quality, int) or not 0 <= quality <= 100:
        raise ValueError("quality must be an integer between 0 and 100")
    if not isinstance(extension, str):
        raise TypeError("extension must be a string")

    ext = extension.lower().lstrip(".")
    if ext not in PHOTO_EXTENSIONS:
        choices = ", ".join(sorted(PHOTO_EXTENSIONS))
        raise ValueError(f"Unsupported extension {extension!r}; choose one of: {choices}")

    target = new_photo_path(tracked=tracked, extension=ext)
    if ext in _JPEG_EXTENSIONS:
        params = [cv2.IMWRITE_JPEG_QUALITY, quality]
    else:
        params = [cv2.IMWRITE_PNG_COMPRESSION, 3]

    if not cv2.imwrite(str(target), frame, params):
        raise OSError(f"OpenCV could not write photo: {target}")
    return target


def capture_photo(
    frame: np.ndarray,
    tracked: bool = False,
    extension: str = "jpg",
    quality: int = 95,
) -> Path:
    """Alias for :func:`save_photo`."""
    return save_photo(frame, tracked=tracked, extension=extension, quality=quality)
