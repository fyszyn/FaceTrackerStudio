"""Haar-cascade face detection and bounding-box annotation."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional, Sequence

import cv2
import numpy as np

CASCADE_FILENAME = "haarcascade_frontalface_default.xml"
FaceBox = tuple[int, int, int, int]


def _cascade_candidates() -> Iterable[Path]:
    """Yield likely locations for OpenCV's default Haar cascade."""
    data_dir = getattr(getattr(cv2, "data", None), "haarcascades", None)
    if data_dir:
        yield Path(data_dir) / CASCADE_FILENAME
    yield Path("/usr/share/opencv4/haarcascades") / CASCADE_FILENAME
    yield Path("/usr/local/share/opencv4/haarcascades") / CASCADE_FILENAME
    yield Path(__file__).resolve().parent / "haarcascades" / CASCADE_FILENAME


class FaceDetector:
    """Detect frontal faces with OpenCV's default Haar cascade."""

    def __init__(
        self,
        scale_factor: float = 1.1,
        min_neighbors: int = 5,
        min_size: tuple[int, int] = (30, 30),
        cascade_path: Optional[str | Path] = None,
    ) -> None:
        if scale_factor <= 1.0:
            raise ValueError("scale_factor must be greater than 1.0")
        if min_neighbors < 0:
            raise ValueError("min_neighbors must be non-negative")
        if min_size[0] <= 0 or min_size[1] <= 0:
            raise ValueError("min_size entries must be positive")
        if not hasattr(cv2, "CascadeClassifier"):
            raise RuntimeError(
                "This OpenCV build has no CascadeClassifier. Install "
                "'opencv-contrib-python'; the 'opencv-python' build lacks "
                "the Haar cascade API."
            )

        cascade_file = self._resolve_cascade(cascade_path)
        classifier = cv2.CascadeClassifier(str(cascade_file))
        if classifier.empty():
            raise RuntimeError(
                f"OpenCV could not load the Haar cascade: {cascade_file}"
            )

        self.scale_factor = float(scale_factor)
        self.min_neighbors = int(min_neighbors)
        self.min_size = (int(min_size[0]), int(min_size[1]))
        self.cascade_path = cascade_file
        self._classifier = classifier

    @staticmethod
    def _resolve_cascade(cascade_path: Optional[str | Path]) -> Path:
        if cascade_path is not None:
            path = Path(cascade_path).expanduser().resolve()
            if not path.is_file():
                raise FileNotFoundError(f"Haar cascade not found: {path}")
            return path

        tried: list[str] = []
        for candidate in _cascade_candidates():
            tried.append(str(candidate))
            if candidate.is_file():
                return candidate
        raise FileNotFoundError(
            f"Could not locate {CASCADE_FILENAME}. Tried: {', '.join(tried)}"
        )

    @staticmethod
    def _to_grayscale(frame: np.ndarray) -> np.ndarray:
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            raise ValueError("frame must be a non-empty numpy array")
        if frame.dtype != np.uint8:
            raise ValueError("frame must use uint8 pixels")
        if frame.ndim == 2:
            return frame
        if frame.ndim == 3 and frame.shape[2] == 3:
            return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if frame.ndim == 3 and frame.shape[2] == 4:
            return cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
        raise ValueError(f"Unsupported frame shape: {frame.shape}")

    def detect(self, frame: np.ndarray) -> list[FaceBox]:
        """Return ``(x, y, width, height)`` boxes for faces in *frame*."""
        gray = self._to_grayscale(frame)
        faces = self._classifier.detectMultiScale(
            gray,
            scaleFactor=self.scale_factor,
            minNeighbors=self.min_neighbors,
            minSize=self.min_size,
        )
        return [(int(x), int(y), int(w), int(h)) for x, y, w, h in faces]

    def draw(
        self,
        frame: np.ndarray,
        faces: Optional[Sequence[FaceBox]] = None,
        color: tuple[int, int, int] = (0, 255, 0),
        thickness: int = 2,
    ) -> np.ndarray:
        """Return a copy of *frame* with rectangles drawn around *faces*.

        The caller's frame is never modified.
        """
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            raise ValueError("frame must be a non-empty numpy array")

        annotated = frame.copy()
        if annotated.ndim == 2:
            annotated = cv2.cvtColor(annotated, cv2.COLOR_GRAY2BGR)

        for x, y, w, h in faces or []:
            cv2.rectangle(
                annotated,
                (int(x), int(y)),
                (int(x + w), int(y + h)),
                color,
                int(thickness),
            )
        return annotated

    def detect_and_draw(
        self, frame: np.ndarray, **draw_options
    ) -> tuple[list[FaceBox], np.ndarray]:
        """Detect faces and return ``(faces, annotated_frame)``."""
        faces = self.detect(frame)
        return faces, self.draw(frame, faces, **draw_options)
