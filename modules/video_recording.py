"""Record frames to MP4/AVI with a single active recorder."""
from __future__ import annotations

import threading
import weakref
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .file_manager import VIDEO_EXTENSIONS, new_recording_path

_CODECS = {"mp4": "mp4v", "avi": "XVID"}
_FOURCC = {ext: cv2.VideoWriter_fourcc(*codec) for ext, codec in _CODECS.items()}

_ACTIVE_LOCK = threading.Lock()
_active_recorder: Optional[weakref.ReferenceType["VideoRecorder"]] = None


def _current_recorder() -> Optional["VideoRecorder"]:
    reference = _active_recorder
    return reference() if reference is not None else None


def is_recording() -> bool:
    """Return ``True`` while any recorder is active."""
    with _ACTIVE_LOCK:
        return _current_recorder() is not None


class VideoRecorder:
    """Write frames to a video file, one recording at a time.

    The writer is created from the first frame of a session, so the video
    resolution always matches the incoming frames exactly.
    """

    def __init__(
        self,
        fps: float = 20.0,
        tracked: bool = False,
        extension: str = "mp4",
    ) -> None:
        if not isinstance(fps, (int, float)) or fps <= 0:
            raise ValueError("fps must be a positive number")
        if not isinstance(extension, str):
            raise TypeError("extension must be a string")
        ext = extension.lower().lstrip(".")
        if ext not in VIDEO_EXTENSIONS:
            choices = ", ".join(sorted(VIDEO_EXTENSIONS))
            raise ValueError(f"Unsupported extension {extension!r}; choose one of: {choices}")

        self.fps = float(fps)
        self.tracked = bool(tracked)
        self.extension = ext
        self._writer: Optional[cv2.VideoWriter] = None
        self._path: Optional[Path] = None
        self._frame_size: Optional[tuple[int, int]] = None

    @property
    def is_recording(self) -> bool:
        return self._writer is not None

    @property
    def path(self) -> Optional[Path]:
        return self._path

    @property
    def frame_size(self) -> Optional[tuple[int, int]]:
        return self._frame_size

    @staticmethod
    def _validate_frame(frame: np.ndarray) -> None:
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            raise ValueError("frame must be a non-empty numpy array")
        if frame.dtype != np.uint8:
            raise ValueError("frame must use uint8 pixels")
        if frame.ndim == 2:
            return
        if frame.ndim == 3 and frame.shape[2] == 3:
            return
        raise ValueError("frame must be grayscale or BGR (3 channels)")

    def start(self, frame: np.ndarray) -> Path:
        """Begin a recording using *frame* to set the video resolution."""
        global _active_recorder

        if self.is_recording:
            raise RuntimeError("This recorder is already recording")
        self._validate_frame(frame)

        with _ACTIVE_LOCK:
            active = _current_recorder()
            if active is not None and active is not self:
                raise RuntimeError("Another recording is already in progress")
            _active_recorder = weakref.ref(self)

        target: Optional[Path] = None
        writer: Optional[cv2.VideoWriter] = None
        try:
            height, width = frame.shape[:2]
            target = new_recording_path(
                tracked=self.tracked, extension=self.extension
            )
            writer = cv2.VideoWriter(
                str(target),
                _FOURCC[self.extension],
                self.fps,
                (width, height),
            )
            if not writer.isOpened():
                raise RuntimeError(
                    f"OpenCV could not open a video writer for {target}"
                )

            writer.write(frame)
            self._writer = writer
            self._path = target
            self._frame_size = (width, height)
            return target
        except Exception:
            if writer is not None:
                writer.release()
            if target is not None:
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    pass
            with _ACTIVE_LOCK:
                if _current_recorder() is self:
                    _active_recorder = None
            raise

    def write(self, frame: np.ndarray) -> None:
        """Append *frame* to the active recording."""
        if self._writer is None:
            raise RuntimeError("Recorder is not active; call start() first")
        self._validate_frame(frame)

        height, width = frame.shape[:2]
        if (width, height) != self._frame_size:
            raise ValueError(
                f"Frame size {(width, height)} does not match the active "
                f"recording size {self._frame_size}"
            )
        self._writer.write(frame)

    def stop(self) -> Optional[Path]:
        """Finish the recording, release the writer, and return the path."""
        global _active_recorder

        writer, self._writer = self._writer, None
        path = self._path
        self._path = None
        self._frame_size = None

        if writer is not None:
            writer.release()
            # This recorder owned the sole active slot; release it even if
            # the weak reference has already been cleared during finalisation.
            with _ACTIVE_LOCK:
                _active_recorder = None
        return path

    def __enter__(self) -> "VideoRecorder":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.stop()
        return False

    def __del__(self) -> None:
        try:
            self.stop()
        except Exception:
            pass
