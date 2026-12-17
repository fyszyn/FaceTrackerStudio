"""Custom Liquid Glass style button for Tkinter using Pillow rendering.

Tkinter doesn't natively support backdrop blur or translucent rounded widgets.
This module simulates Apple's "liquid glass" look by rendering the button as a
PIL image (blurred backdrop + tint + highlight + border) and displaying it on a
tk.Canvas. The widget exposes a small tk.Button-like API used by the app.
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Tuple, Union

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

RGBA = Tuple[int, int, int, int]
ColorLike = Union[str, RGBA]


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _lerp_rgba(c1: RGBA, c2: RGBA, t: float) -> RGBA:
    return (
        int(round(_lerp(c1[0], c2[0], t))),
        int(round(_lerp(c1[1], c2[1], t))),
        int(round(_lerp(c1[2], c2[2], t))),
        int(round(_lerp(c1[3], c2[3], t))),
    )


def _parse_color(color: ColorLike) -> RGBA:
    if isinstance(color, tuple):
        if len(color) == 4:
            return (int(color[0]), int(color[1]), int(color[2]), int(color[3]))
        if len(color) == 3:
            return (int(color[0]), int(color[1]), int(color[2]), 255)
        raise ValueError(f"Unsupported color tuple: {color!r}")
    if not isinstance(color, str):
        raise ValueError(f"Unsupported color: {color!r}")
    s = color.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)
        if len(h) == 8:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16))
    # Fallback for named colors: let PIL resolve via a tiny image.
    tmp = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).point((0, 0), fill=s)
    return tmp.getpixel((0, 0))


def _base_font_px(font: Union[tuple, str, ImageFont.ImageFont, None]) -> int:
    """Nominal font size in pixels, before the render supersample scale."""
    if isinstance(font, tuple) and len(font) > 1:
        try:
            return max(10, int(round(float(font[1]) * 1.25)))  # pt-ish -> px-ish
        except (TypeError, ValueError):
            pass
    return 12


def _load_font(
    font: Union[tuple, str, ImageFont.ImageFont, None],
    size_px: Optional[int] = None,
) -> ImageFont.ImageFont:
    """Load *font* at exactly *size_px* pixels.

    ``size_px`` is the real pixel size in the current drawing space (which may
    be supersampled). The tuple's point size is only used as a fallback when no
    explicit size is given -- it must never override a requested size, or text
    drawn in a supersampled buffer would shrink back down when that buffer is
    scaled to the widget's final size.
    """
    if isinstance(font, ImageFont.ImageFont):
        return font
    family = "DejaVuSans.ttf"
    size = max(1, int(size_px)) if size_px is not None else _base_font_px(font)
    bold = False
    if isinstance(font, tuple) and font:
        family_name = str(font[0])
        if len(font) > 2 and "bold" in str(font[2]).lower():
            bold = True
        # Try common DejaVu naming; fall back to default.
        if "dejavu" in family_name.lower():
            family = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        else:
            # Attempt given family name as a font file name.
            family = family_name
    elif isinstance(font, str) and font:
        family = font
    for candidate in ([ "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", family, "DejaVuSans.ttf"]):
        try:
            return ImageFont.truetype(candidate, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


class LiquidGlassButton(tk.Canvas):
    """A canvas-based rounded glass button with blur/tint/highlight/border.

    The button renders a translucent "liquid glass" surface over a backdrop
    image. It supports hover/press animations and a tk.Button-like API so it can
    be used as a drop-in replacement in this project.
    """

    def __init__(
        self,
        master: tk.Misc,
        text: str = "",
        command: Optional[Callable[[], None]] = None,
        width: int = 160,
        height: int = 44,
        corner_radius: int = 14,
        font: Union[tuple, str, None] = ("DejaVu Sans", 10, "bold"),
        text_color: ColorLike = "#F9FAFB",
        tint: ColorLike = (255, 255, 255, 45),
        hover_tint: Optional[ColorLike] = None,
        press_tint: Optional[ColorLike] = None,
        border: ColorLike = (255, 255, 255, 110),
        blur_radius: float = 10.0,
        backdrop: Union[Image.Image, str, Callable[[], Image.Image], None] = None,
        bg: str = "#1F2937",
        state: str = "normal",
        cursor: str = "hand2",
        padx: int = 14,
        pady: int = 9,
        **kwargs,
    ) -> None:
        self._text = text
        self._command = command
        self._btn_width = max(20, int(width))
        self._btn_height = max(20, int(height))
        self._radius = max(0, int(corner_radius))
        self._font_spec = font
        self._text_color = _parse_color(text_color)
        self._tint_normal = _parse_color(tint)
        self._tint_hover = _parse_color(hover_tint) if hover_tint is not None else self._boost_tint(self._tint_normal, 28)
        self._tint_press = _parse_color(press_tint) if press_tint is not None else self._boost_tint(self._tint_normal, 45)
        self._border_rgba = _parse_color(border)
        self._blur_radius = float(blur_radius)
        self._backdrop_source = backdrop
        self._bg = bg
        self._state = "disabled" if str(state) == "disabled" else "normal"
        self._cursor = cursor
        self._padx = int(padx)
        self._pady = int(pady)

        # interaction / animation
        self._hover = False
        self._pressed = False
        self._hover_progress = 0.0  # 0..1
        self._press_progress = 0.0  # 0..1
        self._anim_after: Optional[str] = None
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._backdrop_cache: Optional[Image.Image] = None
        self._last_render_key: Optional[tuple] = None

        super().__init__(
            master,
            width=self._btn_width,
            height=self._btn_height,
            highlightthickness=0,
            bd=0,
            bg=self._bg,
            cursor=self._cursor if self._state == "normal" else "arrow",
            **kwargs,
        )
        self._image_item = self.create_image(0, 0, anchor="nw", image="")

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", self._on_configure)

        # Initial render after Tk has geometry info.
        self.after_idle(self._render)

    # ------------------------------------------------------------------ API
    def configure(self, **kwargs):  # type: ignore[override]
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if "state" in kwargs:
            self._state = "disabled" if str(kwargs.pop("state")) == "disabled" else "normal"
            super().configure(cursor="arrow" if self._state == "disabled" else self._cursor)
        if "width" in kwargs:
            self._btn_width = max(20, int(kwargs.pop("width")))
            super().configure(width=self._btn_width)
        if "height" in kwargs:
            self._btn_height = max(20, int(kwargs.pop("height")))
            super().configure(height=self._btn_height)
        if "font" in kwargs:
            self._font_spec = kwargs.pop("font")
        if "corner_radius" in kwargs:
            self._radius = max(0, int(kwargs.pop("corner_radius")))
        if "fg" in kwargs or "text_color" in kwargs:
            self._text_color = _parse_color(kwargs.pop("fg", kwargs.pop("text_color", self._text_color)))
        if "tint" in kwargs:
            self._tint_normal = _parse_color(kwargs.pop("tint"))
        if "hover_tint" in kwargs:
            self._tint_hover = _parse_color(kwargs.pop("hover_tint"))
        if "press_tint" in kwargs:
            self._tint_press = _parse_color(kwargs.pop("press_tint"))
        if "border" in kwargs:
            self._border_rgba = _parse_color(kwargs.pop("border"))
        if "blur_radius" in kwargs:
            self._blur_radius = float(kwargs.pop("blur_radius"))
        if "backdrop" in kwargs:
            self._backdrop_source = kwargs.pop("backdrop")
            self._backdrop_cache = None
        if "bg" in kwargs:
            self._bg = str(kwargs.pop("bg"))
            super().configure(bg=self._bg)
        if "cursor" in kwargs:
            self._cursor = str(kwargs.pop("cursor"))
            if self._state != "disabled":
                super().configure(cursor=self._cursor)
        if "padx" in kwargs:
            self._padx = int(kwargs.pop("padx"))
        if "pady" in kwargs:
            self._pady = int(kwargs.pop("pady"))
        if kwargs:
            super().configure(**kwargs)
        self._render()

    config = configure

    def cget(self, key: str):  # type: ignore[override]
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "command":
            return self._command
        if key == "width":
            return self._btn_width
        if key == "height":
            return self._btn_height
        if key == "font":
            return self._font_spec
        if key in ("bg", "background"):
            return self._bg
        return super().cget(key)

    def __getitem__(self, key: str):
        return self.cget(key)

    def set_enabled(self, enabled: bool) -> None:
        self.configure(state="normal" if enabled else "disabled")

    # ---------------------------------------------------------------- events
    def _on_configure(self, _event: tk.Event) -> None:
        # When laid out by grid/pack with sticky, actual size may differ.
        w = max(20, int(self.winfo_width()))
        h = max(20, int(self.winfo_height()))
        if abs(w - self._btn_width) > 1 or abs(h - self._btn_height) > 1:
            self._btn_width, self._btn_height = w, h
            self._render()

    def _on_enter(self, _event: tk.Event) -> None:
        if self._state == "disabled":
            return
        self._hover = True
        self._animate_to(hover_target=1.0, press_target=self._press_progress)

    def _on_leave(self, _event: tk.Event) -> None:
        self._hover = False
        self._pressed = False
        self._animate_to(hover_target=0.0, press_target=0.0)

    def _on_press(self, _event: tk.Event) -> None:
        if self._state == "disabled":
            return
        self._pressed = True
        self._animate_to(hover_target=1.0, press_target=1.0)

    def _on_release(self, event: tk.Event) -> None:
        if self._state == "disabled":
            return
        was_pressed = self._pressed
        self._pressed = False
        # Only fire command if release happens over the button.
        inside = 0 <= event.x <= self._btn_width and 0 <= event.y <= self._btn_height
        self._animate_to(hover_target=1.0 if inside else 0.0, press_target=0.0)
        if was_pressed and inside and callable(self._command):
            self._command()

    # -------------------------------------------------------------- animation
    def _animate_to(self, hover_target: float, press_target: float) -> None:
        if self._anim_after is not None:
            try:
                self.after_cancel(self._anim_after)
            except Exception:
                pass
            self._anim_after = None
        self._anim_step(hover_target, press_target)

    def _anim_step(self, hover_target: float, press_target: float) -> None:
        # Simple easing; finishes in a few frames for a smooth but snappy feel.
        done = True
        for attr, target, speed in (
            ("_hover_progress", hover_target, 0.28),
            ("_press_progress", press_target, 0.35),
        ):
            current = getattr(self, attr)
            if abs(current - target) < 0.02:
                setattr(self, attr, target)
            else:
                setattr(self, attr, current + (target - current) * speed)
                done = False
        self._render()
        if not done:
            self._anim_after = self.after(16, lambda: self._anim_step(hover_target, press_target))
        else:
            self._anim_after = None

    # --------------------------------------------------------------- rendering
    @staticmethod
    def _boost_tint(color: RGBA, delta: int) -> RGBA:
        # Brighten by moving RGB toward white slightly and increasing alpha.
        r, g, b, a = color
        lift = 18
        return (
            min(255, r + lift),
            min(255, g + lift),
            min(255, b + lift),
            min(255, a + delta),
        )

    def _resolve_backdrop(self) -> Image.Image:
        src = self._backdrop_source
        if isinstance(src, Image.Image):
            img = src
        elif isinstance(src, str):
            try:
                img = Image.open(src).convert("RGBA")
            except Exception:
                img = None  # type: ignore[assignment]
        elif callable(src):
            try:
                img = src()
                if img is not None and not isinstance(img, Image.Image):
                    img = None  # type: ignore[assignment]
            except Exception:
                img = None  # type: ignore[assignment]
        else:
            img = None  # type: ignore[assignment]

        if img is None:
            # Fallback: soft gradient backdrop so the glass effect still reads.
            img = self._make_fallback_backdrop(self._btn_width, self._btn_height)
        else:
            img = img.convert("RGBA")
        return img

    def _make_fallback_backdrop(self, w: int, h: int) -> Image.Image:
        # A small vertical gradient; enlarged to cover the button.
        base_top = _parse_color("#243244")
        base_bot = _parse_color("#121A27")
        grad = Image.new("RGBA", (1, max(2, h)), (0, 0, 0, 255))
        px = grad.load()
        for y in range(grad.size[1]):
            t = y / max(1, grad.size[1] - 1)
            px[0, y] = _lerp_rgba(base_top, base_bot, t)
        grad = grad.resize((max(2, w), max(2, h)), Image.Resampling.BILINEAR)
        return grad

    def _get_backdrop_crop(self, w: int, h: int) -> Image.Image:
        # Determine where this button sits relative to the backdrop image.
        backdrop = self._resolve_backdrop()
        bw, bh = backdrop.size
        if bw < w or bh < h:
            # Tile/extend to be safe.
            canvas = Image.new("RGBA", (max(bw, w), max(bh, h)), _parse_color(self._bg))
            canvas.paste(backdrop, (0, 0))
            backdrop = canvas
            bw, bh = backdrop.size

        # Map button position to backdrop coordinates.
        # If an explicit backdrop image is supplied (common for demo/full-window bg),
        # use the widget's absolute position relative to the toplevel so we crop the
        # region behind the button. For smaller/generic backdrops, clamp into bounds.
        try:
            self.update_idletasks()
            x = self.winfo_rootx() - self.winfo_toplevel().winfo_rootx()
            y = self.winfo_rooty() - self.winfo_toplevel().winfo_rooty()
            # If backdrop is smaller than the window, scale mapping proportionally.
            tw = max(1, int(self.winfo_toplevel().winfo_width()))
            th = max(1, int(self.winfo_toplevel().winfo_height()))
            if bw != tw or bh != th:
                x = int(x * (bw / tw))
                y = int(y * (bh / th))
        except Exception:
            x = max(0, (bw - w) // 2)
            y = max(0, (bh - h) // 2)

        x = max(0, min(int(x), bw - w))
        y = max(0, min(int(y), bh - h))
        return backdrop.crop((x, y, x + w, y + h))

    def _render(self) -> None:
        w, h = max(20, int(self._btn_width)), max(20, int(self._btn_height))
        # Render key avoids redundant PhotoImage churn during idle.
        key = (
            w, h, self._text, self._state, round(self._hover_progress, 3), round(self._press_progress, 3),
            self._radius, self._blur_radius, self._tint_normal, self._tint_hover, self._tint_press,
            self._border_rgba, self._text_color, str(self._font_spec), self._padx, self._pady,
            id(self._backdrop_source) if isinstance(self._backdrop_source, Image.Image) else self._backdrop_source,
        )
        if key == self._last_render_key:
            return
        self._last_render_key = key

        scale = 4  # supersample for smooth edges
        W, H = w * scale, h * scale
        radius = min(self._radius * scale, W // 2, H // 2)

        # 1) Backdrop crop + blur
        try:
            crop = self._get_backdrop_crop(w, h)
        except Exception:
            crop = self._make_fallback_backdrop(w, h)
        crop = crop.resize((w, h), Image.Resampling.LANCZOS)
        blurred = crop.filter(ImageFilter.GaussianBlur(radius=self._blur_radius))
        blurred = blurred.resize((W, H), Image.Resampling.LANCZOS)

        # 2) Rounded mask (anti-aliased via supersampling)
        mask = Image.new("L", (W, H), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.rounded_rectangle((0, 0, W - 1, H - 1), radius=radius, fill=255)

        # 3) Glass layers
        glass = Image.new("RGBA", (W, H), (0, 0, 0, 0))

        # Base translucent body to ensure readability over busy backdrops.
        body_alpha = 18
        if self._state == "disabled":
            body_alpha = 12
        body = Image.new("RGBA", (W, H), (20, 28, 40, body_alpha))
        glass = Image.alpha_composite(glass, body)

        # Tint (depends on state/animation)
        tint = self._current_tint()
        tint_layer = Image.new("RGBA", (W, H), tint)
        glass = Image.alpha_composite(glass, tint_layer)

        # Top glossy specular highlight (stronger at top, fades down)
        highlight = self._make_highlight(W, H, radius)
        glass = Image.alpha_composite(glass, highlight)

        # Subtle bottom shade for depth
        shade = self._make_bottom_shade(W, H, radius)
        glass = Image.alpha_composite(glass, shade)

        # Border
        border = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        border_draw = ImageDraw.Draw(border)
        border_width = max(1, 1 * scale)
        border_color = self._border_rgba
        if self._state == "disabled":
            border_color = (border_color[0], border_color[1], border_color[2], max(40, border_color[3] // 2))
        # Inner stroke
        inset = scale // 2
        border_draw.rounded_rectangle(
            (inset, inset, W - 1 - inset, H - 1 - inset),
            radius=max(0, radius - inset),
            outline=border_color,
            width=border_width,
        )
        glass = Image.alpha_composite(glass, border)

        # Compose onto blurred backdrop using mask
        result = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        result.paste(blurred, (0, 0))
        result = Image.alpha_composite(result, glass)
        result.putalpha(mask)

        # 4) Text -- draw in the supersampled space so it downscales to a
        # readable size along with the rest of the button.
        draw = ImageDraw.Draw(result)
        base_px = _base_font_px(self._font_spec)
        font = _load_font(self._font_spec, size_px=base_px * scale)
        text = self._text
        # Fit text if needed, but never shrink below a legible final size.
        max_text_w = W - (self._padx * 2 * scale)
        font = self._fit_font(font, text, max_text_w, min_px=9 * scale)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (W - tw) / 2 - bbox[0]
        ty = (H - th) / 2 - bbox[1] - (1 * scale)  # slight optical lift
        text_color = self._text_color
        if self._state == "disabled":
            text_color = (text_color[0], text_color[1], text_color[2], 140)
        # Soft shadow for contrast
        shadow = (0, 0, 0, 90 if self._state != "disabled" else 50)
        draw.text((tx, ty + scale), text, font=font, fill=shadow)
        draw.text((tx, ty), text, font=font, fill=text_color)

        # Downscale to final size (smooth edges)
        final = result.resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(final)
        self.itemconfigure(self._image_item, image=self._photo)

    def _fit_font(self, font: ImageFont.ImageFont, text: str, max_width: int, min_px: int) -> ImageFont.ImageFont:
        if not text:
            return font
        try:
            # Quick measure loop, in supersampled pixels.
            size = getattr(font, "size", min_px)
            draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
            while size > min_px:
                bbox = draw.textbbox((0, 0), text, font=font)
                tw = bbox[2] - bbox[0]
                if tw <= max_width:
                    break
                size -= 1
                font = _load_font(self._font_spec, size_px=size)
            return font
        except Exception:
            return font

    def _current_tint(self) -> RGBA:
        if self._state == "disabled":
            r, g, b, a = self._tint_normal
            return (r, g, b, max(20, int(a * 0.55)))
        # Blend normal -> hover -> press
        tint = _lerp_rgba(self._tint_normal, self._tint_hover, _clamp(self._hover_progress))
        tint = _lerp_rgba(tint, self._tint_press, _clamp(self._press_progress))
        return tint

    def _make_highlight(self, W: int, H: int, radius: int) -> Image.Image:
        # A glossy highlight concentrated near the top edge.
        hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(hl)
        # Highlight intensity responds to hover/press and shifts slightly when pressed.
        top_alpha = int(_lerp(70, 120, _clamp(self._hover_progress)))
        top_alpha = int(_lerp(top_alpha, 145, _clamp(self._press_progress)))
        if self._state == "disabled":
            top_alpha = 35
        # Shift highlight down a touch on press to simulate press.
        y_shift = int(_lerp(0, H * 0.06, _clamp(self._press_progress)))
        # Main top glow band
        band_h = max(2, int(H * 0.62))
        for i in range(band_h):
            t = i / max(1, band_h - 1)
            # Ease out
            a = int(top_alpha * (1.0 - t) * (1.0 - t))
            if a <= 0:
                continue
            y = i + y_shift
            if y >= H:
                break
            color = (255, 255, 255, a)
            draw.line([(0, y), (W, y)], fill=color)

        # Mask highlight to rounded shape with a soft top inset.
        mask = Image.new("L", (W, H), 0)
        mdraw = ImageDraw.Draw(mask)
        inset = max(1, H // 18)
        mdraw.rounded_rectangle((inset, inset, W - 1 - inset, H - 1 - inset), radius=max(0, radius - inset), fill=255)
        hl.putalpha(_multiply_alpha(hl.split()[-1], mask))
        return hl

    def _make_bottom_shade(self, W: int, H: int, radius: int) -> Image.Image:
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(shade)
        if self._state == "disabled":
            max_a = 10
        else:
            max_a = int(_lerp(18, 10, _clamp(self._hover_progress)))
        band_h = max(2, int(H * 0.45))
        start = H - band_h
        for i in range(band_h):
            t = i / max(1, band_h - 1)
            a = int(max_a * (t * t))
            if a <= 0:
                continue
            y = start + i
            draw.line([(0, y), (W, y)], fill=(0, 0, 0, a))
        mask = Image.new("L", (W, H), 0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.rounded_rectangle((0, 0, W - 1, H - 1), radius=radius, fill=255)
        shade.putalpha(_multiply_alpha(shade.split()[-1], mask))
        return shade


def _multiply_alpha(a: Image.Image, b: Image.Image) -> Image.Image:
    """Multiply two 'L' images (like ImageChops.multiply)."""
    try:
        from PIL import ImageChops  # type: ignore
        return ImageChops.multiply(a, b)
    except Exception:
        # Fallback: conservative min (keeps mask constraint).
        return Image.eval(a, lambda px: px)


def make_liquid_glass_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    width: int = 160,
    height: int = 42,
    font: Union[tuple, str, None] = ("DejaVu Sans", 10, "bold"),
    radius: int = 14,
    backdrop: Union[Image.Image, str, Callable[[], Image.Image], None] = None,
    tint: ColorLike = (255, 255, 255, 45),
    border: ColorLike = (255, 255, 255, 110),
    blur_radius: float = 10.0,
    state: str = "normal",
) -> LiquidGlassButton:
    """Convenience factory for a LiquidGlassButton."""
    return LiquidGlassButton(
        parent,
        text=text,
        command=command,
        width=width,
        height=height,
        corner_radius=radius,
        font=font,
        tint=tint,
        border=border,
        blur_radius=blur_radius,
        backdrop=backdrop,
        state=state,
    )
