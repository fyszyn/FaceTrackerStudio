"""Dark-themed Tkinter dashboard and gallery for FaceTracker Studio."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageTk

from modules import (
    Camera,
    FaceDetector,
    VideoRecorder,
    list_available_cameras,
    save_photo,
)
from modules.file_manager import PHOTOS_DIR, RECORDINGS_DIR

from . import theme

_UNSET = object()


class Dashboard(tk.Tk):
    """Main application window with live preview, controls and status bar."""

    FRAME_INTERVAL_MS = 30
    RECONNECT_INTERVAL_MS = 2000
    MESSAGE_TIMEOUT_MS = 4000
    RECORDING_TIMER_MS = 250
    REC_BLINK_MS = 500

    def __init__(
        self,
        *,
        camera: Optional[Camera] = None,
        detector: object = _UNSET,
        auto_start_camera: bool = True,
    ) -> None:
        super().__init__()
        self.title("FaceTracker Studio")
        theme.apply_theme(self)
        self.minsize(theme.WINDOW_MIN_WIDTH, theme.WINDOW_MIN_HEIGHT)
        self._center_window(theme.WINDOW_WIDTH, theme.WINDOW_HEIGHT)

        self.camera = camera if camera is not None else Camera(index=0)

        self.detector: Optional[FaceDetector]
        self._detector_error: Optional[str] = None
        if detector is _UNSET:
            self.detector = None
            try:
                self.detector = FaceDetector()
            except Exception as exc:  # pragma: no cover - depends on OpenCV build
                self._detector_error = str(exc)
        else:
            self.detector = detector  # type: ignore[assignment]
            if detector is None:
                self._detector_error = "Face detector unavailable"

        self.recorder: Optional[VideoRecorder] = None
        self._recording_tracked = False
        self._detection_before_recording: Optional[bool] = None

        self._current_frame: Optional[np.ndarray] = None
        self._tracked_frame: Optional[np.ndarray] = None
        self._photo_image: Optional[ImageTk.PhotoImage] = None
        self._after_id: Optional[str] = None
        self._reconnect_id: Optional[str] = None
        self._message_after_id: Optional[str] = None
        self._record_timer_after_id: Optional[str] = None
        self._rec_blink_after_id: Optional[str] = None
        self._closing = False
        self._camera_ok = False
        self._read_failures = 0
        self._face_count = 0
        self._gallery: Optional[GalleryWindow] = None
        self._recording_started_at: Optional[float] = None
        self._rec_blink_on = True

        self.detection_var = tk.BooleanVar(value=self.detector is not None)
        self.preview_mode_var = tk.StringVar(value="tracked")
        self.camera_var = tk.StringVar(value=f"Camera {self.camera.index}")
        self._available_cameras: list[int] = [self.camera.index]

        self._build_ui()
        self._refresh_camera_options()
        self._update_detection_status()
        self._refresh_controls()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if auto_start_camera:
            self._connect_camera()
        else:
            self._set_camera_status("Offline", theme.TEXT_MUTED)
            self._display_placeholder("Camera is offline")

        self._schedule_frame()

    # ------------------------------------------------------------------ layout
    def _center_window(self, width: int, height: int) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_header()
        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 12))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self._build_preview(body)
        self._build_controls(body)
        self._build_status_bar()

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=theme.BG)
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 12))
        header.grid_columnconfigure(0, weight=1)

        title_block = tk.Frame(header, bg=theme.BG)
        title_block.grid(row=0, column=0, sticky="w")
        tk.Label(
            title_block,
            text="FaceTracker Studio",
            bg=theme.BG,
            fg=theme.TEXT,
            font=theme.TITLE_FONT,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="Real-time face detection, photo capture and recording",
            bg=theme.BG,
            fg=theme.TEXT_MUTED,
            font=theme.SUBTITLE_FONT,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        self.camera_status = tk.Label(
            header,
            text="● Camera: Offline",
            bg=theme.BG,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
        )
        self.camera_status.grid(row=0, column=1, sticky="e")

    def _build_preview(self, parent: tk.Misc) -> None:
        panel = tk.Frame(
            parent,
            bg=theme.PANEL,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
        )
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        header = tk.Frame(panel, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        header.grid_columnconfigure(0, weight=1)
        tk.Label(
            header,
            text="LIVE CAMERA",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SECTION_FONT,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self.preview_status = tk.Label(
            header,
            text="Offline",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
        )
        self.preview_status.grid(row=0, column=1, sticky="e")

        self.preview = tk.Canvas(
            panel,
            width=theme.PREVIEW_WIDTH,
            height=theme.PREVIEW_HEIGHT,
            bg=theme.PREVIEW_BG,
            highlightthickness=0,
        )
        self.preview.grid(row=1, column=0, padx=16, pady=(0, 16))

        self._preview_image_id = self.preview.create_image(
            0, 0, anchor="nw", state="hidden"
        )
        self._preview_placeholder_id = self.preview.create_text(
            theme.PREVIEW_WIDTH // 2,
            theme.PREVIEW_HEIGHT // 2,
            text="Camera feed unavailable",
            fill=theme.TEXT_MUTED,
            font=theme.PREVIEW_FONT,
            justify="center",
        )

        self._rec_rect_id = self.preview.create_rectangle(
            16, 16, 80, 42, fill=theme.RECORD_RED, outline="", state="hidden"
        )
        self._rec_dot_id = self.preview.create_oval(
            24, 25, 34, 35, fill="#FFFFFF", outline="", state="hidden"
        )
        self._rec_text_id = self.preview.create_text(
            44,
            29,
            text="REC",
            fill="#FFFFFF",
            font=(theme.FONT_FAMILY, 9, "bold"),
            anchor="w",
            state="hidden",
        )

        self._face_count_overlay_id = self.preview.create_text(
            theme.PREVIEW_WIDTH - 12,
            12,
            text="Faces: 0",
            fill=theme.ACCENT_BLUE,
            font=theme.SMALL_FONT,
            anchor="ne",
            state="hidden",
        )

    def _build_controls(self, parent: tk.Misc) -> None:
        panel = tk.Frame(
            parent,
            bg=theme.PANEL,
            width=360,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
        )
        panel.grid(row=0, column=1, sticky="ns")
        panel.pack_propagate(False)

        inner = tk.Frame(panel, bg=theme.PANEL)
        inner.pack(fill="both", expand=True, padx=16, pady=16)

        theme.make_section_label(inner, "Camera").pack(fill="x")
        camera_row = tk.Frame(inner, bg=theme.PANEL)
        camera_row.pack(fill="x", pady=(8, 0))
        camera_row.grid_columnconfigure(0, weight=1)

        self.camera_combo = ttk.Combobox(
            camera_row,
            textvariable=self.camera_var,
            state="readonly",
            values=[f"Camera {i}" for i in self._available_cameras],
            width=14,
        )
        self.camera_combo.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.camera_combo.bind("<<ComboboxSelected>>", self._on_camera_selected)
        self.refresh_cameras_button = theme.make_button(
            camera_row,
            "Refresh",
            self._refresh_camera_options,
            kind="neutral",
            height=40,
        )
        self.refresh_cameras_button.grid(row=0, column=1, sticky="e")

        theme.make_section_label(inner, "Capture").pack(fill="x", pady=(18, 0))
        photo_row = tk.Frame(inner, bg=theme.PANEL)
        photo_row.pack(fill="x", pady=(8, 0))
        photo_row.grid_columnconfigure(0, weight=1)
        photo_row.grid_columnconfigure(1, weight=1)

        self.original_photo_button = theme.make_button(
            photo_row,
            "Original Photo",
            lambda: self._take_photo(False),
            kind="teal",
            height=42,
        )
        self.original_photo_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.tracked_photo_button = theme.make_button(
            photo_row,
            "Tracked Photo",
            lambda: self._take_photo(True),
            kind="blue",
            height=42,
        )
        self.tracked_photo_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        theme.make_section_label(inner, "Recording").pack(fill="x", pady=(22, 0))
        record_row = tk.Frame(inner, bg=theme.PANEL)
        record_row.pack(fill="x", pady=(8, 0))
        record_row.grid_columnconfigure(0, weight=1)
        record_row.grid_columnconfigure(1, weight=1)

        self.original_recording_button = theme.make_button(
            record_row,
            "Original Recording",
            lambda: self._start_recording(False),
            kind="record",
            height=50,
        )
        self.original_recording_button.grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        self.tracked_recording_button = theme.make_button(
            record_row,
            "Tracked Recording",
            lambda: self._start_recording(True),
            kind="record",
            height=50,
        )
        self.tracked_recording_button.grid(
            row=0, column=1, sticky="ew", padx=(4, 0)
        )

        self.stop_recording_button = theme.make_button(
            inner, "Stop Recording", self._stop_recording, kind="stop", height=44
        )
        self.stop_recording_button.pack(fill="x", pady=(8, 0))

        self.recording_timer_label = tk.Label(
            inner,
            text="Timer: 00:00",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
            anchor="w",
        )
        self.recording_timer_label.pack(fill="x", pady=(6, 0))

        theme.make_section_label(inner, "Detection").pack(fill="x", pady=(22, 0))
        self.detection_toggle = tk.Checkbutton(
            inner,
            text="Face Detection",
            variable=self.detection_var,
            command=self._on_detection_toggle,
            indicatoron=False,
            bg=theme.NEUTRAL,
            fg=theme.TEXT,
            activebackground=theme.TEAL_HOVER,
            activeforeground=theme.TEXT,
            selectcolor=theme.ACCENT_TEAL,
            font=theme.BUTTON_FONT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=14,
            pady=9,
            cursor="hand2",
            anchor="center",
        )
        self.detection_toggle.pack(fill="x", pady=(8, 0))

        preview_row = tk.Frame(inner, bg=theme.PANEL)
        preview_row.pack(fill="x", pady=(8, 0))
        preview_row.grid_columnconfigure(1, weight=1)
        tk.Label(
            preview_row,
            text="Preview",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.preview_mode_combo = ttk.Combobox(
            preview_row,
            textvariable=self.preview_mode_var,
            state="readonly",
            values=["tracked", "original"],
            width=12,
        )
        self.preview_mode_combo.grid(row=0, column=1, sticky="ew")
        self.preview_mode_combo.bind("<<ComboboxSelected>>", self._on_preview_mode_change)

        self.detection_hint = tk.Label(
            inner,
            text="Draw green boxes around detected faces",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
            anchor="w",
            justify="left",
            wraplength=280,
        )
        self.detection_hint.pack(fill="x", pady=(6, 0))

        self.gallery_button = theme.make_button(
            inner, "Open Gallery", self._open_gallery, kind="neutral", height=42
        )
        self.gallery_button.pack(fill="x", side="bottom")

        spacer = tk.Frame(inner, bg=theme.PANEL)
        spacer.pack(fill="both", expand=True)

    def _build_status_bar(self) -> None:
        bar = tk.Frame(
            self,
            bg=theme.PANEL,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
        )
        bar.grid(row=2, column=0, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)

        self.message_label = tk.Label(
            bar,
            text="Ready",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.STATUS_FONT,
            anchor="w",
        )
        self.message_label.grid(row=0, column=0, sticky="w", padx=16, pady=8)

        indicators = tk.Frame(bar, bg=theme.PANEL)
        indicators.grid(row=0, column=1, sticky="e", padx=16, pady=8)

        self.detection_status_label = tk.Label(
            indicators,
            text="● Detection: On",
            bg=theme.PANEL,
            fg=theme.ACCENT_TEAL,
            font=theme.STATUS_FONT,
        )
        self.detection_status_label.pack(side="left")

        tk.Label(
            indicators,
            text="│",
            bg=theme.PANEL,
            fg=theme.BORDER,
            font=theme.STATUS_FONT,
        ).pack(side="left", padx=10)

        self.face_count_label = tk.Label(
            indicators,
            text="Faces: 0",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.STATUS_FONT,
        )
        self.face_count_label.pack(side="left")

        tk.Label(
            indicators,
            text="│",
            bg=theme.PANEL,
            fg=theme.BORDER,
            font=theme.STATUS_FONT,
        ).pack(side="left", padx=10)

        self.recording_status_label = tk.Label(
            indicators,
            text="○ Recording: Idle",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.STATUS_FONT,
        )
        self.recording_status_label.pack(side="left")

        tk.Label(
            indicators,
            text="│",
            bg=theme.PANEL,
            fg=theme.BORDER,
            font=theme.STATUS_FONT,
        ).pack(side="left", padx=10)

        self.recording_timer_status_label = tk.Label(
            indicators,
            text="00:00",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.STATUS_FONT,
        )
        self.recording_timer_status_label.pack(side="left")

    # ----------------------------------------------------------------- preview
    def _schedule_frame(self) -> None:
        if not self._closing:
            self._after_id = self.after(self.FRAME_INTERVAL_MS, self._tick)

    def _tick(self) -> None:
        self._after_id = None
        if self._closing:
            return
        try:
            if self._camera_ok:
                self._process_frame()
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self._set_message(f"Preview error: {exc}", error=True)
        finally:
            self._schedule_frame()

    def _process_frame(self) -> None:
        raw_frame = self.camera.read()
        if raw_frame is None:
            self._read_failures += 1
            if self._read_failures >= 10:
                self._handle_camera_loss()
            return

        self._read_failures = 0
        self._current_frame = raw_frame

        detector = self.detector
        preview_tracked = self.preview_mode_var.get() == "tracked"
        should_detect = detector is not None and (
            self.detection_var.get()
            or (self.recorder is not None and self._recording_tracked)
            or preview_tracked
        )

        faces: list[tuple[int, int, int, int]] = []
        tracked_frame = raw_frame.copy()
        if should_detect and detector is not None:
            try:
                faces = detector.detect(raw_frame)
                for x, y, w, h in faces:
                    cv2.rectangle(
                        tracked_frame,
                        (x, y),
                        (x + w, y + h),
                        (0, 255, 0),
                        2,
                    )
            except Exception as exc:
                self._set_message(f"Detection error: {exc}", error=True)

        self._tracked_frame = tracked_frame
        self._face_count = len(faces) if should_detect else 0

        show_tracked_preview = should_detect and preview_tracked
        display_frame = tracked_frame if show_tracked_preview else raw_frame
        self._display_frame(display_frame)
        self._update_detection_status()

        if self.recorder is not None:
            try:
                self.recorder.write(
                    tracked_frame if self._recording_tracked else raw_frame
                )
            except Exception as exc:
                self._stop_recording(show_message=False)
                self._set_message(f"Recording stopped: {exc}", error=True)
                messagebox.showerror("Recording stopped", str(exc), parent=self)

    def _display_frame(self, frame: np.ndarray) -> None:
        if frame.ndim == 2:
            rgb = cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
        elif frame.ndim == 3 and frame.shape[2] == 4:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGRA2RGB)
        else:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        image = Image.fromarray(rgb)
        image.thumbnail(
            (theme.PREVIEW_WIDTH, theme.PREVIEW_HEIGHT),
            Image.Resampling.LANCZOS,
        )

        canvas_image = Image.new(
            "RGB",
            (theme.PREVIEW_WIDTH, theme.PREVIEW_HEIGHT),
            theme.PREVIEW_BG,
        )
        canvas_image.paste(
            image,
            (
                (theme.PREVIEW_WIDTH - image.width) // 2,
                (theme.PREVIEW_HEIGHT - image.height) // 2,
            ),
        )

        self._photo_image = ImageTk.PhotoImage(canvas_image, master=self)
        self.preview.itemconfigure(
            self._preview_image_id, image=self._photo_image, state="normal"
        )
        self.preview.itemconfigure(self._preview_placeholder_id, state="hidden")
        if self._camera_ok:
            self._set_camera_status("Live", theme.ACCENT_TEAL)
        self._update_rec_overlay()
        self._update_face_count_overlay()

    def _display_placeholder(self, text: str) -> None:
        self._photo_image = None
        self.preview.itemconfigure(self._preview_image_id, state="hidden")
        self.preview.itemconfigure(
            self._preview_placeholder_id, text=text, state="normal"
        )
        self._update_rec_overlay()
        self._update_face_count_overlay()

    def _update_rec_overlay(self) -> None:
        visible = self.recorder is not None and self._rec_blink_on
        badge_state = "normal" if self.recorder is not None else "hidden"
        dot_state = "normal" if visible else "hidden"
        self.preview.itemconfigure(self._rec_rect_id, state=badge_state)
        self.preview.itemconfigure(self._rec_text_id, state=dot_state)
        self.preview.itemconfigure(self._rec_dot_id, state=dot_state)

    def _update_face_count_overlay(self) -> None:
        if self._camera_ok and self.detector is not None and (
            self.detection_var.get() or self.preview_mode_var.get() == "tracked"
        ):
            self.preview.itemconfigure(
                self._face_count_overlay_id,
                text=f"Faces: {self._face_count}",
                state="normal",
            )
        else:
            self.preview.itemconfigure(self._face_count_overlay_id, state="hidden")

    # ----------------------------------------------------------------- camera
    def _cancel_reconnect(self) -> None:
        if self._reconnect_id is not None:
            try:
                self.after_cancel(self._reconnect_id)
            except tk.TclError:
                pass
            self._reconnect_id = None

    def _connect_camera(self, *, allow_reconnect: bool = True) -> bool:
        if self._closing:
            return False

        self._cancel_reconnect()
        if self.camera.is_open():
            self.camera.release()

        # Keep the placeholder up until a real frame is drawn.  open() can
        # succeed even when the chosen mode never produces frames.
        self._display_placeholder("Connecting camera...")
        error_text = ""
        try:
            opened = self.camera.open()
            if opened:
                warmed = False
                for _ in range(5):
                    frame = self.camera.read()
                    if frame is not None and getattr(frame, "size", 0) > 0:
                        warmed = True
                        break
                    time.sleep(0.05)
                if not warmed:
                    opened = False
                    error_text = "camera opened but produced no frames"
                    try:
                        self.camera.release()
                    except Exception:
                        pass
        except Exception as exc:
            opened = False
            error_text = str(exc)
            try:
                self.camera.release()
            except Exception:
                pass

        self._camera_ok = opened
        self._read_failures = 0

        if opened:
            self._set_camera_status("Connecting", theme.ACCENT_BLUE)
            self._set_message("Camera connected; waiting for frame...")
        else:
            self._set_camera_status("Offline", theme.RECORD_RED)
            self._display_placeholder("Camera unavailable\nRetrying...")
            detail = f": {error_text}" if error_text else ""
            self._set_message(f"Camera unavailable{detail}; retrying...", error=True)
            if allow_reconnect:
                self._schedule_reconnect()

        self._refresh_controls()
        return opened

    def _schedule_reconnect(self) -> None:
        if self._closing or self._reconnect_id is not None:
            return
        self._reconnect_id = self.after(
            self.RECONNECT_INTERVAL_MS, self._reconnect
        )

    def _reconnect(self) -> None:
        self._reconnect_id = None
        if self._closing or self._camera_ok:
            return
        self._connect_camera()

    def _handle_camera_loss(self) -> None:
        if not self._camera_ok:
            return

        self._camera_ok = False
        self._read_failures = 0
        try:
            self.camera.release()
        except Exception:
            pass

        if self.recorder is not None:
            self._stop_recording(show_message=False)
            self._set_message(
                "Recording stopped: camera disconnected", error=True
            )

        self._current_frame = None
        self._tracked_frame = None
        self._face_count = 0
        self._update_detection_status()
        self._refresh_controls()

        self._set_camera_status("Offline", theme.RECORD_RED)
        self._display_placeholder("Camera disconnected\nReconnecting...")
        self._set_message("Camera disconnected; reconnecting...", error=True)
        self._schedule_reconnect()

    def _set_camera_status(self, text: str, color: str) -> None:
        self.camera_status.configure(text=f"● Camera: {text}", fg=color)
        self.preview_status.configure(text=text, fg=color)

    def _refresh_camera_options(self) -> None:
        try:
            cameras = list_available_cameras(10)
        except Exception:
            cameras = []

        if not cameras:
            cameras = [self.camera.index]
        if self.camera.index not in cameras:
            cameras.insert(0, self.camera.index)

        self._available_cameras = cameras
        values = [f"Camera {index}" for index in cameras]
        self.camera_combo.configure(values=values)
        self.camera_var.set(f"Camera {self.camera.index}")

    def _on_camera_selected(self, _event: object = None) -> None:
        if self.recorder is not None:
            self.camera_var.set(f"Camera {self.camera.index}")
            self._set_message("Stop recording before switching camera", error=True)
            return

        selected = self.camera_var.get().strip()
        try:
            index = int(selected.rsplit(" ", 1)[-1])
        except Exception:
            self.camera_var.set(f"Camera {self.camera.index}")
            return
        if index == self.camera.index:
            return

        self.camera.index = index
        self._camera_ok = False
        self._read_failures = 0
        self._current_frame = None
        self._tracked_frame = None
        self._face_count = 0
        self._display_placeholder("Connecting camera...")
        self._connect_camera()

    # ----------------------------------------------------------------- status
    def _format_elapsed(self) -> str:
        if self._recording_started_at is None:
            return "00:00"
        elapsed = max(0, int(time.monotonic() - self._recording_started_at))
        minutes, seconds = divmod(elapsed, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def _update_recording_timer_labels(self) -> None:
        text = self._format_elapsed()
        self.recording_timer_label.configure(text=f"Timer: {text}")
        self.recording_timer_status_label.configure(text=text)

    def _tick_recording_timer(self) -> None:
        self._record_timer_after_id = None
        if self._closing or self.recorder is None:
            return
        self._update_recording_timer_labels()
        self._record_timer_after_id = self.after(
            self.RECORDING_TIMER_MS, self._tick_recording_timer
        )

    def _start_recording_timer(self) -> None:
        self._recording_started_at = time.monotonic()
        self._update_recording_timer_labels()
        if self._record_timer_after_id is None:
            self._record_timer_after_id = self.after(
                self.RECORDING_TIMER_MS, self._tick_recording_timer
            )

    def _stop_recording_timer(self) -> None:
        if self._record_timer_after_id is not None:
            try:
                self.after_cancel(self._record_timer_after_id)
            except tk.TclError:
                pass
            self._record_timer_after_id = None
        self._recording_started_at = None
        self._update_recording_timer_labels()

    def _blink_recording_indicator(self) -> None:
        self._rec_blink_after_id = None
        if self._closing or self.recorder is None:
            self._rec_blink_on = True
            self._update_rec_overlay()
            return
        self._rec_blink_on = not self._rec_blink_on
        self._update_rec_overlay()
        self._update_detection_status()
        self._rec_blink_after_id = self.after(self.REC_BLINK_MS, self._blink_recording_indicator)

    def _start_recording_blink(self) -> None:
        self._rec_blink_on = True
        self._update_rec_overlay()
        if self._rec_blink_after_id is None:
            self._rec_blink_after_id = self.after(self.REC_BLINK_MS, self._blink_recording_indicator)

    def _stop_recording_blink(self) -> None:
        if self._rec_blink_after_id is not None:
            try:
                self.after_cancel(self._rec_blink_after_id)
            except tk.TclError:
                pass
            self._rec_blink_after_id = None
        self._rec_blink_on = True
        self._update_rec_overlay()

    def _update_detection_status(self) -> None:
        if self.detector is None:
            detection_text = "● Detection: Unavailable"
            detection_color = theme.RECORD_RED
        elif self.detection_var.get():
            detection_text = "● Detection: On"
            detection_color = theme.ACCENT_TEAL
        else:
            detection_text = "○ Detection: Off"
            detection_color = theme.TEXT_MUTED

        self.detection_status_label.configure(
            text=detection_text, fg=detection_color
        )
        self.face_count_label.configure(
            text=f"Faces: {self._face_count}",
            fg=(
                theme.ACCENT_BLUE
                if self._face_count
                else theme.TEXT_MUTED
            ),
        )
        self._update_face_count_overlay()

        if self.recorder is None:
            self.recording_status_label.configure(
                text="○ Recording: Idle", fg=theme.TEXT_MUTED
            )
            self.recording_timer_status_label.configure(fg=theme.TEXT_MUTED)
            self.recording_timer_label.configure(fg=theme.TEXT_MUTED)
        else:
            mode = "Tracked" if self._recording_tracked else "Original"
            dot = "●" if self._rec_blink_on else "○"
            self.recording_status_label.configure(
                text=f"{dot} Recording: {mode}", fg=theme.RECORD_RED
            )
            self.recording_timer_status_label.configure(fg=theme.RECORD_RED)
            self.recording_timer_label.configure(fg=theme.RECORD_RED)

    def _set_message(self, text: str, error: bool = False) -> None:
        if self._message_after_id is not None:
            try:
                self.after_cancel(self._message_after_id)
            except tk.TclError:
                pass
            self._message_after_id = None

        self.message_label.configure(
            text=text,
            fg=theme.RECORD_RED if error else theme.TEXT_MUTED,
        )
        if not error:
            self._message_after_id = self.after(
                self.MESSAGE_TIMEOUT_MS, self._clear_message
            )

    def _clear_message(self) -> None:
        self._message_after_id = None
        if not self._closing:
            self.message_label.configure(text="Ready", fg=theme.TEXT_MUTED)

    def _refresh_controls(self) -> None:
        camera_ready = self._camera_ok
        detector_ready = self.detector is not None
        recording = self.recorder is not None

        theme.set_button_enabled(
            self.original_photo_button, camera_ready and not recording
        )
        theme.set_button_enabled(
            self.tracked_photo_button,
            camera_ready and not recording and detector_ready,
        )
        theme.set_button_enabled(
            self.original_recording_button, camera_ready and not recording
        )
        theme.set_button_enabled(
            self.tracked_recording_button,
            camera_ready and not recording and detector_ready,
        )
        theme.set_button_enabled(self.stop_recording_button, recording)
        theme.set_button_enabled(self.gallery_button, True)
        theme.set_button_enabled(self.refresh_cameras_button, not recording)

        self.camera_combo.configure(state="disabled" if recording else "readonly")
        self.preview_mode_combo.configure(
            state="readonly" if detector_ready else "disabled"
        )

        toggle_state = (
            "disabled" if (recording or not detector_ready) else "normal"
        )
        self.detection_toggle.configure(
            state=toggle_state,
            cursor="arrow" if toggle_state == "disabled" else "hand2",
        )

        if detector_ready:
            self.detection_hint.configure(
                text="Draw green boxes around detected faces. Preview mode controls display.",
                fg=theme.TEXT_MUTED,
            )
        else:
            self.detection_hint.configure(
                text=self._detector_error or "Face detector unavailable",
                fg=theme.RECORD_RED,
            )

    # ----------------------------------------------------------------- actions
    def _on_detection_toggle(self) -> None:
        if self.detector is None:
            self.detection_var.set(False)
            return
        if not self.detection_var.get() and self.preview_mode_var.get() != "tracked":
            self._face_count = 0
            if self._current_frame is not None:
                self._display_frame(self._current_frame)
        self._update_detection_status()

    def _on_preview_mode_change(self, _event: object = None) -> None:
        if self.detector is None:
            self.preview_mode_var.set("original")
        if self._current_frame is not None:
            show_tracked = self.preview_mode_var.get() == "tracked" and self.detector is not None
            frame = self._tracked_frame if (show_tracked and self._tracked_frame is not None) else self._current_frame
            self._display_frame(frame)
        self._update_detection_status()

    def _take_photo(self, tracked: bool) -> None:
        frame = self._current_frame
        if frame is None:
            self._set_message("No camera frame available", error=True)
            return

        try:
            if tracked:
                detector = self.detector
                if detector is None:
                    raise RuntimeError("Face detector is unavailable")
                faces = detector.detect(frame)
                frame_to_save = detector.draw(frame, faces)
            else:
                frame_to_save = frame

            path = save_photo(frame_to_save, tracked=tracked, extension="jpg")
        except Exception as exc:
            self._set_message(f"Photo capture failed: {exc}", error=True)
            messagebox.showerror("Photo capture failed", str(exc), parent=self)
            return

        label = "tracked" if tracked else "original"
        self._set_message(f"Saved {label} photo: {path.name}")
        self._refresh_gallery()

    def _recording_fps(self) -> float:
        try:
            fps = self.camera.get_fps() if self.camera.is_open() else 0.0
        except Exception:
            fps = 0.0
        if not 1.0 <= fps <= 120.0:
            fps = 20.0
        return min(fps, 60.0)

    def _start_recording(self, tracked: bool) -> None:
        if self.recorder is not None:
            return

        frame = self._current_frame
        if frame is None:
            self._set_message("No camera frame available", error=True)
            return

        detector = self.detector
        if tracked and detector is None:
            self._set_message("Face detector is unavailable", error=True)
            return

        previous_detection = self.detection_var.get()
        try:
            if tracked:
                self.detection_var.set(True)
                faces = detector.detect(frame)  # type: ignore[union-attr]
                first_frame = detector.draw(frame, faces)  # type: ignore[union-attr]
            else:
                first_frame = frame

            recorder = VideoRecorder(
                fps=self._recording_fps(),
                tracked=tracked,
                extension="mp4",
            )
            path = recorder.start(first_frame)
        except Exception as exc:
            self.detection_var.set(previous_detection)
            self._set_message(f"Could not start recording: {exc}", error=True)
            messagebox.showerror("Recording failed", str(exc), parent=self)
            return

        self._detection_before_recording = previous_detection
        self.recorder = recorder
        self._recording_tracked = tracked
        self._start_recording_timer()
        self._start_recording_blink()
        self._refresh_controls()
        self._update_rec_overlay()
        self._update_detection_status()

        label = "tracked" if tracked else "original"
        self._set_message(f"Recording {label} video: {path.name}")

    def _stop_recording(self, show_message: bool = True) -> None:
        recorder = self.recorder
        if recorder is None:
            return

        was_tracked = self._recording_tracked
        self.recorder = None
        self._recording_tracked = False
        self._stop_recording_timer()
        self._stop_recording_blink()

        path = None
        try:
            path = recorder.stop()
        except Exception as exc:
            self._set_message(f"Could not finalise recording: {exc}", error=True)

        if self._detection_before_recording is not None:
            self.detection_var.set(self._detection_before_recording)
            self._detection_before_recording = None

        self._refresh_controls()
        self._update_rec_overlay()
        self._update_detection_status()

        if show_message and path is not None:
            label = "tracked" if was_tracked else "original"
            self._set_message(f"Saved {label} recording: {path.name}")
        if path is not None:
            self._refresh_gallery()

    def _open_gallery(self) -> None:
        if self._gallery is not None:
            try:
                if self._gallery.winfo_exists():
                    self._gallery.deiconify()
                    self._gallery.lift()
                    self._gallery.focus_force()
                    self._gallery.refresh()
                    return
            except tk.TclError:
                pass
            self._gallery = None
        self._gallery = GalleryWindow(self)

    def _refresh_gallery(self) -> None:
        if self._gallery is None:
            return
        try:
            if self._gallery.winfo_exists():
                self._gallery.refresh()
            else:
                self._gallery = None
        except tk.TclError:
            self._gallery = None

    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True

        for after_id in (
            self._after_id,
            self._reconnect_id,
            self._message_after_id,
            self._record_timer_after_id,
            self._rec_blink_after_id,
        ):
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
        self._after_id = None
        self._reconnect_id = None
        self._message_after_id = None
        self._record_timer_after_id = None
        self._rec_blink_after_id = None

        try:
            self._stop_recording(show_message=False)
        except Exception:
            pass

        try:
            self.camera.release()
        except Exception:
            pass

        self._current_frame = None
        self._tracked_frame = None

        if self._gallery is not None:
            try:
                self._gallery.destroy()
            except tk.TclError:
                pass
            self._gallery = None

        self.destroy()


class GalleryWindow(tk.Toplevel):
    """Thumbnail browser for captured photos and recordings."""

    MAX_PHOTOS = 60
    GRID_COLUMNS = 3
    THUMB_SIZE = (170, 115)

    def __init__(self, dashboard: Dashboard) -> None:
        super().__init__(dashboard)
        self._dashboard = dashboard
        self.title("Gallery - FaceTracker Studio")
        self.configure(bg=theme.BG)
        self.geometry("960x680")
        self.minsize(920, 540)
        self.transient(dashboard)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._thumbnails: list[ImageTk.PhotoImage] = []
        self._recordings: list[Path] = []

        self._build_ui()
        self._populate()

    # ------------------------------------------------------------------ layout
    def _build_ui(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        header = tk.Frame(self, bg=theme.BG)
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 12))
        header.grid_columnconfigure(0, weight=1)

        title_block = tk.Frame(header, bg=theme.BG)
        title_block.grid(row=0, column=0, sticky="w")
        tk.Label(
            title_block,
            text="Gallery",
            bg=theme.BG,
            fg=theme.TEXT,
            font=theme.TITLE_FONT,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="Captured photos and recordings",
            bg=theme.BG,
            fg=theme.TEXT_MUTED,
            font=theme.SUBTITLE_FONT,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        actions = tk.Frame(header, bg=theme.BG)
        actions.grid(row=0, column=1, sticky="e")
        theme.make_button(
            actions, "Open Photos Folder", self._open_photos_folder, kind="neutral", height=40
        ).pack(side="left", padx=(0, 8))
        theme.make_button(
            actions, "Open Recordings Folder", self._open_recordings_folder, kind="neutral", height=40
        ).pack(side="left", padx=(0, 8))
        theme.make_button(
            actions, "Refresh", self.refresh, kind="teal", height=40
        ).pack(side="left", padx=(0, 8))
        theme.make_button(
            actions, "Close", self._on_close, kind="neutral", height=40
        ).pack(side="left")

        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 20))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0)

        self._build_photos_panel(body)
        self._build_recordings_panel(body)

    def _build_photos_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(
            parent,
            bg=theme.PANEL,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
        )
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        header = tk.Frame(panel, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        header.grid_columnconfigure(0, weight=1)
        tk.Label(
            header,
            text="PHOTOS",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SECTION_FONT,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._photo_count_label = tk.Label(
            header,
            text="0",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
        )
        self._photo_count_label.grid(row=0, column=1, sticky="e")

        container = tk.Frame(panel, bg=theme.PANEL)
        container.grid(row=1, column=0, sticky="nsew", padx=(16, 8), pady=(0, 16))
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self._photos_canvas = tk.Canvas(
            container, bg=theme.PANEL, highlightthickness=0, bd=0
        )
        self._photos_canvas.grid(row=0, column=0, sticky="nsew")

        scrollbar = tk.Scrollbar(
            container,
            orient="vertical",
            command=self._photos_canvas.yview,
            bg=theme.NEUTRAL,
            troughcolor=theme.PANEL,
            activebackground=theme.NEUTRAL_HOVER,
            highlightthickness=0,
            bd=0,
            width=12,
        )
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        self._photos_canvas.configure(yscrollcommand=scrollbar.set)

        self._photos_grid = tk.Frame(self._photos_canvas, bg=theme.PANEL)
        self._photos_window = self._photos_canvas.create_window(
            (0, 0), window=self._photos_grid, anchor="nw"
        )
        self._photos_grid.bind("<Configure>", self._sync_photo_scrollregion)
        self._photos_canvas.bind("<Configure>", self._resize_photo_grid)

    def _build_recordings_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(
            parent,
            bg=theme.PANEL,
            width=280,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
        )
        panel.grid(row=0, column=1, sticky="ns")
        panel.pack_propagate(False)

        inner = tk.Frame(panel, bg=theme.PANEL)
        inner.pack(fill="both", expand=True, padx=16, pady=16)

        header = tk.Frame(inner, bg=theme.PANEL)
        header.pack(fill="x")
        tk.Label(
            header,
            text="RECORDINGS",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SECTION_FONT,
            anchor="w",
        ).pack(side="left")
        self._recording_count_label = tk.Label(
            header,
            text="0",
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
        )
        self._recording_count_label.pack(side="right")

        list_frame = tk.Frame(inner, bg=theme.PANEL)
        list_frame.pack(fill="both", expand=True, pady=(10, 10))
        list_frame.grid_rowconfigure(0, weight=1)
        list_frame.grid_columnconfigure(0, weight=1)

        self._recordings_list = tk.Listbox(
            list_frame,
            bg=theme.PREVIEW_BG,
            fg=theme.TEXT,
            selectbackground=theme.ACCENT_BLUE,
            selectforeground=theme.BG,
            activestyle="none",
            exportselection=False,
            highlightthickness=0,
            bd=0,
            font=theme.SMALL_FONT,
        )
        self._recordings_list.grid(row=0, column=0, sticky="nsew")

        scrollbar = tk.Scrollbar(
            list_frame,
            orient="vertical",
            command=self._recordings_list.yview,
            bg=theme.NEUTRAL,
            troughcolor=theme.PANEL,
            activebackground=theme.NEUTRAL_HOVER,
            highlightthickness=0,
            bd=0,
            width=12,
        )
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        self._recordings_list.configure(yscrollcommand=scrollbar.set)
        self._recordings_list.bind(
            "<Double-Button-1>", lambda _event: self._open_selected_recording()
        )

        theme.make_button(
            inner,
            "Open Recording",
            self._open_selected_recording,
            kind="blue",
            height=42,
        ).pack(fill="x")

    # ----------------------------------------------------------------- content
    @staticmethod
    def _mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    def _photo_files(self) -> list[Path]:
        try:
            files = [
                path
                for path in PHOTOS_DIR.iterdir()
                if path.is_file()
                and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
            ]
        except OSError:
            return []
        files.sort(key=self._mtime, reverse=True)
        return files[: self.MAX_PHOTOS]

    def _recording_files(self) -> list[Path]:
        try:
            files = [
                path
                for path in RECORDINGS_DIR.iterdir()
                if path.is_file()
                and path.suffix.lower() in {".mp4", ".avi"}
            ]
        except OSError:
            return []
        files.sort(key=self._mtime, reverse=True)
        return files

    def refresh(self) -> None:
        self._populate()

    def _populate(self) -> None:
        self._populate_photos()
        self._populate_recordings()

    def _open_photos_folder(self) -> None:
        self._open_path(PHOTOS_DIR)

    def _open_recordings_folder(self) -> None:
        self._open_path(RECORDINGS_DIR)

    def _populate_photos(self) -> None:
        for child in self._photos_grid.winfo_children():
            child.destroy()
        self._thumbnails.clear()

        photos = self._photo_files()
        self._photo_count_label.configure(text=str(len(photos)))

        if not photos:
            tk.Label(
                self._photos_grid,
                text="No photos yet.\nCapture a photo to see it here.",
                bg=theme.PANEL,
                fg=theme.TEXT_MUTED,
                font=theme.SMALL_FONT,
                justify="left",
            ).grid(row=0, column=0, sticky="w", pady=8)
            return

        for column in range(self.GRID_COLUMNS):
            self._photos_grid.grid_columnconfigure(
                column, weight=1, uniform="photo"
            )

        for index, path in enumerate(photos):
            row, column = divmod(index, self.GRID_COLUMNS)
            cell = self._create_photo_cell(path)
            cell.grid(
                row=row,
                column=column,
                sticky="nw",
                padx=(0, 10),
                pady=(0, 12),
            )

    def _create_photo_cell(self, path: Path) -> tk.Frame:
        cell = tk.Frame(self._photos_grid, bg=theme.PANEL, cursor="hand2")
        photo: Optional[ImageTk.PhotoImage] = None
        try:
            with Image.open(path) as image:
                image = image.convert("RGB")
                image.thumbnail(self.THUMB_SIZE, Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(image, master=self)
        except Exception:
            photo = None

        if photo is None:
            tk.Label(
                cell,
                text="Preview unavailable",
                bg=theme.PREVIEW_BG,
                fg=theme.TEXT_MUTED,
                font=theme.SMALL_FONT,
                width=22,
                height=6,
            ).pack()
        else:
            self._thumbnails.append(photo)
            preview = tk.Label(
                cell,
                image=photo,
                bg=theme.PREVIEW_BG,
                bd=0,
                cursor="hand2",
            )
            preview.pack()
            preview.bind(
                "<Button-1>", lambda _event, item=path: self._show_photo(item)
            )

        caption = tk.Label(
            cell,
            text=path.name,
            bg=theme.PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.CAPTION_FONT,
            wraplength=self.THUMB_SIZE[0],
            justify="left",
            anchor="w",
            cursor="hand2",
        )
        caption.pack(fill="x", pady=(4, 0))
        caption.bind(
            "<Button-1>", lambda _event, item=path: self._show_photo(item)
        )
        return cell

    def _populate_recordings(self) -> None:
        self._recordings_list.delete(0, tk.END)
        self._recordings = self._recording_files()
        self._recording_count_label.configure(text=str(len(self._recordings)))

        if not self._recordings:
            self._recordings_list.insert(tk.END, "No recordings yet")
            return

        for path in self._recordings:
            self._recordings_list.insert(tk.END, path.name)

    def _sync_photo_scrollregion(self, _event: tk.Event) -> None:
        bbox = self._photos_canvas.bbox("all")
        if bbox is not None:
            self._photos_canvas.configure(scrollregion=bbox)

    def _resize_photo_grid(self, event: tk.Event) -> None:
        self._photos_canvas.itemconfigure(self._photos_window, width=event.width)

    def _open_selected_recording(self) -> None:
        selection = self._recordings_list.curselection()
        if not selection or not self._recordings:
            return
        index = int(selection[0])
        if index >= len(self._recordings):
            return
        self._open_path(self._recordings[index])

    def _show_photo(self, path: Path) -> None:
        viewer = tk.Toplevel(self)
        viewer.title(f"{path.name} - FaceTracker Studio")
        viewer.configure(bg=theme.BG)
        viewer.transient(self)

        try:
            with Image.open(path) as image:
                image = image.convert("RGB")
                image.thumbnail((900, 650), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(image, master=viewer)
        except Exception as exc:
            messagebox.showerror("Photo preview", str(exc), parent=self)
            viewer.destroy()
            return

        setattr(viewer, "_photo_image", photo)
        tk.Label(viewer, image=photo, bg=theme.BG).pack(padx=16, pady=(16, 8))

        footer = tk.Frame(viewer, bg=theme.BG)
        footer.pack(fill="x", padx=16, pady=(0, 16))
        tk.Label(
            footer,
            text=path.name,
            bg=theme.BG,
            fg=theme.TEXT_MUTED,
            font=theme.SMALL_FONT,
            anchor="w",
        ).pack(side="left")
        theme.make_button(
            footer,
            "Open Externally",
            lambda: self._open_path(path),
            kind="neutral",
        ).pack(side="right")

    @staticmethod
    def _open_path(path: Path) -> None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            messagebox.showerror("Open file", str(exc))

    def _on_close(self) -> None:
        if self._dashboard._gallery is self:
            self._dashboard._gallery = None
        self.destroy()


def run() -> None:
    """Launch the FaceTracker Studio dashboard."""
    app = Dashboard()
    app.mainloop()


if __name__ == "__main__":
    run()
