# FaceTracker Studio

A desktop webcam studio for real-time face detection, photo capture and video recording — built with Python, OpenCV and Tkinter, wrapped in a dark-themed dashboard.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![OpenCV](https://img.shields.io/badge/OpenCV-contrib-green)
![Platform](https://img.shields.io/badge/Platform-Linux-lightgrey)

## Features

- **Live camera preview** with automatic reconnection if the camera drops
- **Face detection** using OpenCV's Haar cascade, with a toggle and a live face count
- **Photo capture** — save either the clean frame or a tracked frame with face boxes drawn on it
- **Video recording** — record clean or tracked video, with a single active recording at a time
- **Gallery window** — browse captured photos and recordings, preview them and open them in the system viewer
- **Organized output** — files are timestamped and written to `output/photos` and `output/recordings`
- **Dark theme** with a responsive, button-driven control panel

## Requirements

- Python 3.10 or newer
- Tkinter (`python3-tk` on Debian/Ubuntu)
- A working webcam

Core Python packages:

| Package | Purpose |
| --- | --- |
| `opencv-contrib-python` | Camera access, Haar cascades, image/video writing |
| `numpy` | Frame arrays |
| `pillow` | Rendering frames in Tkinter |

> `requirements.txt` is a full freeze of the development environment, so it also lists
> unrelated system/ROS packages. If installation fails, install the three core packages
> above instead.

## Installation

```bash
git clone https://github.com/fyszyn/FaceTrackerStudio.git
cd FaceTrackerStudio

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
# or, minimally:
pip install opencv-contrib-python numpy pillow
```

## Usage

```bash
source venv/bin/activate
python main.py
```

The dashboard opens and connects to the default camera (index `0`). From there you can:

1. Toggle **Face Detection** to draw green boxes around detected faces.
2. Capture an **original photo** (clean frame) or a **tracked photo** (annotated frame).
3. Start an **original recording** or a **tracked recording**, then stop it when done.
4. Open the **Gallery** to review, preview and open saved media.

Output files use the following naming scheme:

```text
output/
├── photos/
│   ├── original_YYYYMMDD_HHMMSS.jpg
│   └── tracked_YYYYMMDD_HHMMSS.jpg
└── recordings/
    ├── original_YYYYMMDD_HHMMSS.mp4
    └── tracked_YYYYMMDD_HHMMSS.mp4
```

If two files are created within the same second, a numeric suffix (`_1`, `_2`, …) is appended.

## Project Structure

```text
FaceTrackerStudio/
├── main.py                  # Entry point: builds backend modules and launches the dashboard
├── gui/
│   ├── dashboard.py         # Main window, preview loop, controls and gallery
│   └── theme.py             # Colors, fonts, layout constants and themed widgets
├── modules/
│   ├── camera.py            # Safe wrapper around cv2.VideoCapture
│   ├── face_detection.py    # Haar-cascade detector and box annotation
│   ├── file_manager.py      # Output directories and unique filenames
│   ├── photo_capture.py     # Save frames as JPG/PNG
│   └── video_recording.py   # Record frames as MP4/AVI
├── output/
│   ├── photos/              # Captured photos (git-ignored)
│   └── recordings/          # Recorded videos (git-ignored)
├── requirements.txt
└── README.md
```

## Notes

- The camera opens at its default resolution (no manual resolution selection). The live preview is scaled to fit the dashboard canvas.
- The face detector needs an OpenCV build with `CascadeClassifier`; `opencv-contrib-python` is required because the plain `opencv-python` build lacks the Haar cascade API on some platforms.
- If the camera is unavailable, the dashboard shows an offline state and retries the connection automatically.
