"""Output directory management and unique filename generation.

Photos are written to ``output/photos`` and recordings to
``output/recordings``.  Filenames follow the pattern::

    original_YYYYMMDD_HHMMSS.<ext>
    tracked_YYYYMMDD_HHMMSS.<ext>

If more than one file is created within the same second, a numeric suffix
(``_1``, ``_2``, ...) is appended to keep names unique.
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
PHOTOS_DIR = OUTPUT_DIR / "photos"
RECORDINGS_DIR = OUTPUT_DIR / "recordings"

PHOTO_EXTENSIONS = frozenset({"jpg", "jpeg", "png"})
VIDEO_EXTENSIONS = frozenset({"mp4", "avi"})

_LOCK = threading.Lock()
_ISSUED_PATHS: set[Path] = set()


def ensure_directories() -> None:
    """Create the output directories if they do not already exist."""
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)


def _normalise_extension(extension: str, allowed: frozenset[str]) -> str:
    if not isinstance(extension, str):
        raise TypeError("extension must be a string")
    normalised = extension.lower().lstrip(".")
    if normalised not in allowed:
        choices = ", ".join(sorted(allowed))
        raise ValueError(f"Unsupported extension {extension!r}; choose one of: {choices}")
    return normalised


def _unique_path(directory: Path, prefix: str, extension: str) -> Path:
    with _LOCK:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = directory / f"{prefix}_{stamp}.{extension}"
        counter = 1
        while candidate.exists() or candidate in _ISSUED_PATHS:
            candidate = directory / f"{prefix}_{stamp}_{counter}.{extension}"
            counter += 1
        _ISSUED_PATHS.add(candidate)
        return candidate


def new_photo_path(tracked: bool = False, extension: str = "jpg") -> Path:
    """Return a unique path for a still image in ``output/photos``."""
    ext = _normalise_extension(extension, PHOTO_EXTENSIONS)
    prefix = "tracked" if tracked else "original"
    return _unique_path(PHOTOS_DIR, prefix, ext)


def new_recording_path(tracked: bool = False, extension: str = "mp4") -> Path:
    """Return a unique path for a video in ``output/recordings``."""
    ext = _normalise_extension(extension, VIDEO_EXTENSIONS)
    prefix = "tracked" if tracked else "original"
    return _unique_path(RECORDINGS_DIR, prefix, ext)


ensure_directories()
