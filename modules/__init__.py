"""Backend modules for FaceTracker Studio."""

from .camera import Camera, list_available_cameras
from .face_detection import FaceDetector
from .file_manager import (
    OUTPUT_DIR,
    PHOTOS_DIR,
    RECORDINGS_DIR,
    ensure_directories,
    new_photo_path,
    new_recording_path,
)
from .photo_capture import capture_photo, save_photo
from .video_recording import VideoRecorder, is_recording

__all__ = [
    "Camera",
    "list_available_cameras",
    "FaceDetector",
    "VideoRecorder",
    "OUTPUT_DIR",
    "PHOTOS_DIR",
    "RECORDINGS_DIR",
    "ensure_directories",
    "new_photo_path",
    "new_recording_path",
    "capture_photo",
    "save_photo",
    "is_recording",
]
