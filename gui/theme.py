"""Dark theme palette, fonts and widget helpers for FaceTracker Studio."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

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

# Layout -----------------------------------------------------------------------
PREVIEW_WIDTH = 640
PREVIEW_HEIGHT = 480
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 720
WINDOW_MIN_WIDTH = 1070
WINDOW_MIN_HEIGHT = 660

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


def make_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    kind: str = "neutral",
    width: Optional[int] = None,
) -> tk.Button:
    """Create a flat, dark-themed button with hover feedback."""
    normal, hover, foreground = _BUTTON_PALETTES[kind]
    button = tk.Button(
        parent,
        text=text,
        command=command,
        bg=normal,
        fg=foreground,
        activebackground=hover,
        activeforeground=foreground,
        disabledforeground=DISABLED_FG,
        relief="flat",
        bd=0,
        highlightthickness=0,
        padx=14,
        pady=9,
        font=BUTTON_FONT,
        cursor="hand2",
        anchor="center",
    )
    if width is not None:
        button.configure(width=width)
    _bind_hover(button, normal, hover)
    return button


def _bind_hover(button: tk.Button, normal: str, hover: str) -> None:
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


def set_button_enabled(button: tk.Button, enabled: bool) -> None:
    """Enable/disable a themed button while keeping its dark colours."""
    if enabled:
        button.configure(
            state="normal",
            bg=getattr(button, "_normal_bg", NEUTRAL),
            cursor="hand2",
        )
    else:
        button.configure(state="disabled", bg=DISABLED_BG, cursor="arrow")
