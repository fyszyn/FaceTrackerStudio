"""Webcam access through OpenCV's ``VideoCapture``."""
from __future__ import annotations

from typing import Optional

import cv2
import numpy as np


def list_available_cameras(max_index: int = 10) -> list[int]:
    """Return camera indexes that can be opened.

    This probes indexes ``0..max_index`` and releases them immediately.
    """
    available: list[int] = []
    for index in range(max_index + 1):
        capture = cv2.VideoCapture(index)
        try:
            if capture.isOpened():
                available.append(index)
        finally:
            capture.release()
    return available


class Camera:
    """A small, safe wrapper around ``cv2.VideoCapture``.

    Parameters
    ----------
    index:
        Camera index understood by OpenCV (usually ``0`` for the default
        webcam).
    fps:
        Optional capture frame-rate hint applied when the device is opened.
        The driver may ignore or adjust this value.
    """

    def __init__(self, index: int = 0, *, fps: Optional[float] = None) -> None:
        self.index = int(index)
        self.fps = fps
        self._capture: Optional[cv2.VideoCapture] = None

    def open(self) -> bool:
        """Open the camera and return ``True`` when a device was opened."""
        self.release()
        capture = cv2.VideoCapture(self.index)
        if not capture.isOpened():
            capture.release()
            return False

        if self.fps is not None:
            capture.set(cv2.CAP_PROP_FPS, float(self.fps))

        self._capture = capture
        return True

    def read(self) -> Optional[np.ndarray]:
        """Read one frame, or return ``None`` when the camera is unavailable."""
        capture = self._capture
        if capture is None or not capture.isOpened():
            return None
        ok, frame = capture.read()
        if not ok or frame is None:
            return None
        return frame

    def is_open(self) -> bool:
        """Return ``True`` while the underlying capture device is open."""
        return self._capture is not None and self._capture.isOpened()

    def is_connected(self) -> bool:
        """Alias for :meth:`is_open`, used by status indicators."""
        return self.is_open()

    def release(self) -> None:
        """Release the capture device.  Safe to call multiple times."""
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.release()

    def get_width(self) -> int:
        """Return the negotiated frame width, or ``0`` when closed."""
        if self._capture is None:
            return 0
        return int(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH))

    def get_height(self) -> int:
        """Return the negotiated frame height, or ``0`` when closed."""
        if self._capture is None:
            return 0
        return int(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def get_fps(self) -> float:
        """Return the negotiated frame rate, or ``0.0`` when closed."""
        if self._capture is None:
            return 0.0
        return float(self._capture.get(cv2.CAP_PROP_FPS))

    def __enter__(self) -> "Camera":
        if not self.open():
            raise RuntimeError(f"Could not open camera index {self.index}")
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.release()
        return False

    def __del__(self) -> None:
        try:
            self.release()
        except Exception:
            pass
