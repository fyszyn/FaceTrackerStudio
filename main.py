"""Entry point for FaceTracker Studio: wires backend modules into the dashboard."""
from __future__ import annotations

from gui import theme
from gui.dashboard import Dashboard
from modules import Camera, FaceDetector


def main() -> None:
    """Create the backend modules and launch the dashboard."""
    camera = Camera(
        index=0,
        width=theme.PREVIEW_WIDTH,
        height=theme.PREVIEW_HEIGHT,
    )
    try:
        detector = FaceDetector()
    except Exception:
        # The dashboard shows "Detection: Unavailable" and disables the toggle.
        detector = None

    app = Dashboard(camera=camera, detector=detector)
    app.mainloop()


if __name__ == "__main__":
    main()
