"""Dark theme palette, fonts and widget helpers for FaceTracker Studio."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFilter

from .liquid_glass_button import LiquidGlassButton

# Core palette -----------------------------------------------------------------
BG = "#111827"
PANEL = "#1F2937"
PANEL_ALT = "#172033"
PREVIEW_BG = "#0B1220"
ACCENT_TEAL = "#14B8A6"
ACCENT_BLUE = "#38BDF8"
RECORD_RED = "#EF4444"
TEXT = "#F9FAFB"
TEXT_MUTED = "#9CA3AF"
BORDER = "#374151"

# Interaction and state colours ------------------------------------------------
TEAL_HOVER = "#0D9488"
BLUE_HOVER = "#0284C7"
RED_HOVER = "#DC2626"
NEUTRAL = "#374151"
NEUTRAL_HOVER = "#4B5563"
STOP_BG = "#7F1D1D"
STOP_HOVER = "#991B1B"
DISABLED_BG = "#273244"
DISABLED_FG = "#6B7280"
SUCCESS = "#22C55E"

# Liquid glass button defaults -------------------------------------------------
GLASS_BLUR_RADIUS = 10.0
GLASS_RADIUS = 16
GLASS_BORDER = (255, 255, 255, 110)
_GLASS_BACKDROP_CACHE: Image.Image | None = None

# Layout -----------------------------------------------------------------------
PREVIEW_WIDTH = 640
PREVIEW_HEIGHT = 480
WINDOW_WIDTH = 1140
WINDOW_HEIGHT = 740
WINDOW_MIN_WIDTH = 1110
WINDOW_MIN_HEIGHT = 680

# Fonts ------------------------------------------------------------------------
FONT_FAMILY = "DejaVu Sans"
TITLE_FONT = (FONT_FAMILY, 18, "bold")
SUBTITLE_FONT = (FONT_FAMILY, 10)
SECTION_FONT = (FONT_FAMILY, 9, "bold")
BODY_FONT = (FONT_FAMILY, 11)
BUTTON_FONT = (FONT_FAMILY, 10, "bold")
SMALL_FONT = (FONT_FAMILY, 9)
STATUS_FONT = (FONT_FAMILY, 9)
PREVIEW_FONT = (FONT_FAMILY, 12)
CAPTION_FONT = (FONT_FAMILY, 8)

_BUTTON_PALETTES = {
    "teal": (ACCENT_TEAL, TEAL_HOVER, BG),
    "blue": (ACCENT_BLUE, BLUE_HOVER, BG),
    "record": (RECORD_RED, RED_HOVER, "#FFFFFF"),
    "stop": (STOP_BG, STOP_HOVER, "#FFFFFF"),
    "neutral": (NEUTRAL, NEUTRAL_HOVER, TEXT),
}

# Per-kind glass tints (semi-transparent) used by LiquidGlassButton.
_GLASS_TINTS = {
    # Neutral/utility: frosted white glass.
    "neutral": ((255, 255, 255, 38), (255, 255, 255, 62), (255, 255, 255, 82)),
    # Teal/blue actions: colored glass while keeping translucency.
    "teal": ((20, 184, 166, 58), (20, 184, 166, 86), (20, 184, 166, 108)),
    "blue": ((56, 189, 248, 58), (56, 189, 248, 86), (56, 189, 248, 108)),
    # Recording actions: red glass.
    "record": ((239, 68, 68, 62), (239, 68, 68, 92), (239, 68, 68, 115)),
    # Stop: deeper red glass.
    "stop": ((185, 28, 28, 78), (220, 38, 38, 105), (239, 68, 68, 128)),
}


def apply_theme(root: tk.Misc) -> ttk.Style:
    """Apply base colours and ttk defaults to *root*."""
    root.configure(bg=BG)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT, font=BODY_FONT)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("Panel.TLabel", background=PANEL, foreground=TEXT, font=BODY_FONT)
    style.configure(
        "Muted.TLabel", background=PANEL, foreground=TEXT_MUTED, font=SMALL_FONT
    )
    style.configure(
        "Status.TLabel", background=PANEL, foreground=TEXT, font=STATUS_FONT
    )
    style.configure(
        "TScrollbar",
        background=NEUTRAL,
        troughcolor=PANEL,
        bordercolor=PANEL,
        arrowcolor=TEXT_MUTED,
    )
    return style


def make_section_label(parent: tk.Misc, text: str) -> tk.Label:
    """Create a small uppercase section heading for a panel."""
    return tk.Label(
        parent,
        text=text.upper(),
        bg=PANEL,
        fg=TEXT_MUTED,
        font=SECTION_FONT,
        anchor="w",
    )


def _glass_backdrop() -> Image.Image:
    """Return a cached abstract backdrop used behind glass buttons.

    The glass effect needs an image to blur. For panel buttons we use a subtle
    dark abstract gradient with soft color blooms so the blur/tint reads as
    translucent glass instead of a flat color.
    """
    global _GLASS_BACKDROP_CACHE
    if _GLASS_BACKDROP_CACHE is not None:
        return _GLASS_BACKDROP_CACHE

    w, h = 900, 700
    top = (20, 34, 52, 255)
    bottom = (10, 16, 28, 255)
    img = Image.new("RGBA", (w, h), top)
    draw = ImageDraw.Draw(img)
    # Vertical gradient base
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    # Soft color blooms to make blur visible through the glass.
    blobs = [
        ((120, 90), 220, (56, 189, 248, 90)),
        ((760, 120), 260, (20, 184, 166, 85)),
        ((520, 520), 300, (99, 102, 241, 70)),
        ((220, 560), 240, (239, 68, 68, 45)),
        ((700, 560), 200, (255, 255, 255, 35)),
    ]
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for (cx, cy), radius, color in blobs:
        od.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color)
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=40))
    img = Image.alpha_composite(img, overlay)
    _GLASS_BACKDROP_CACHE = img
    return img


def make_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    kind: str = "neutral",
    width: Optional[int] = None,
    height: int = 42,
    font: tuple = BUTTON_FONT,
    radius: int = GLASS_RADIUS,
    backdrop: Image.Image | str | Callable[[], Image.Image] | None = None,
) -> LiquidGlassButton:
    """Create a liquid-glass styled button.

    Returns a LiquidGlassButton (tk.Canvas subclass) with a tk.Button-like API
    (text/command/state/width/height configure + cget) so existing code can use it.
    """
    normal, _hover, foreground = _BUTTON_PALETTES.get(kind, _BUTTON_PALETTES["neutral"])
    tints = _GLASS_TINTS.get(kind, _GLASS_TINTS["neutral"])
    tint, hover_tint, press_tint = tints

    # Approximate width from text when an explicit width isn't given.
    # Tk "width" for buttons is in character units; convert roughly to pixels.
    if width is None:
        char_w = max(8, len(text) + 2)
        px_width = max(110, char_w * 8)
    else:
        # Caller may pass character-ish width; treat small values as chars.
        px_width = int(width) if int(width) > 40 else max(80, int(width) * 8)

    button = LiquidGlassButton(
        parent,
        text=text,
        command=command,
        width=px_width,
        height=height,
        corner_radius=radius,
        font=font,
        text_color=foreground if kind != "teal" and kind != "blue" else "#F9FAFB",
        tint=tint,
        hover_tint=hover_tint,
        press_tint=press_tint,
        border=GLASS_BORDER,
        blur_radius=GLASS_BLUR_RADIUS,
        backdrop=backdrop if backdrop is not None else _glass_backdrop(),
        bg=PANEL,
        cursor="hand2",
    )
    # Keep legacy attributes for any code that inspects them.
    setattr(button, "_normal_bg", normal)
    setattr(button, "_hover_bg", _hover)
    return button


def _bind_hover(button: tk.Button, normal: str, hover: str) -> None:
    """Legacy hover binder for plain tk.Button widgets (kept for compatibility)."""
    setattr(button, "_normal_bg", normal)
    setattr(button, "_hover_bg", hover)

    def on_enter(_event: tk.Event) -> None:
        if str(button["state"]) != "disabled":
            button.configure(bg=hover)

    def on_leave(_event: tk.Event) -> None:
        if str(button["state"]) != "disabled":
            button.configure(bg=normal)

    button.bind("<Enter>", on_enter)
    button.bind("<Leave>", on_leave)


def set_button_enabled(button: tk.Misc, enabled: bool) -> None:
    """Enable/disable a themed or glass button.

    Supports both plain tk.Button widgets and LiquidGlassButton canvases.
    """
    if isinstance(button, LiquidGlassButton):
        button.set_enabled(enabled)
        return
    if enabled:
        button.configure(
            state="normal",
            bg=getattr(button, "_normal_bg", NEUTRAL),
            cursor="hand2",
        )
    else:
        button.configure(state="disabled", bg=DISABLED_BG, cursor="arrow")
