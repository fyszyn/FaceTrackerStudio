"""Runnable demo for LiquidGlassButton.

Shows the custom Tkinter+Pillow "liquid glass" button floating over a vibrant
abstract background. The button crops the background behind it, applies a
Gaussian blur, then draws a translucent tinted rounded surface with a specular
highlight and luminous border.

Run:
    python demo_liquid_glass_button.py
"""
from __future__ import annotations

import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageTk, ImageFont

from gui.liquid_glass_button import LiquidGlassButton


def make_background(width: int, height: int) -> Image.Image:
    """Create a vibrant abstract background so the glass blur is visible."""
    # Base diagonal gradient
    base = Image.new("RGBA", (width, height), "#0b1020")
    draw = ImageDraw.Draw(base)
    top = (18, 16, 60)
    mid = (12, 90, 140)
    bottom = (180, 50, 120)
    for y in range(height):
        t = y / max(1, height - 1)
        if t < 0.5:
            tt = t / 0.5
            c = tuple(int(top[i] + (mid[i] - top[i]) * tt) for i in range(3))
        else:
            tt = (t - 0.5) / 0.5
            c = tuple(int(mid[i] + (bottom[i] - mid[i]) * tt) for i in range(3))
        draw.line([(0, y), (width, y)], fill=c + (255,))

    # Color blobs
    blobs = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blobs)
    blob_specs = [
        ((width * 0.2, height * 0.25), 220, (255, 120, 60, 200)),
        ((width * 0.75, height * 0.3), 260, (0, 220, 200, 180)),
        ((width * 0.6, height * 0.75), 280, (120, 90, 255, 190)),
        ((width * 0.25, height * 0.8), 200, (255, 220, 90, 160)),
        ((width * 0.85, height * 0.8), 180, (255, 70, 140, 170)),
    ]
    for (cx, cy), r, color in blob_specs:
        bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    blobs = blobs.filter(ImageFilter.GaussianBlur(radius=30))
    img = Image.alpha_composite(base, blobs)

    # Soft rings/lines for detail (helps show blur)
    detail = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dd = ImageDraw.Draw(detail)
    for i in range(8):
        x0 = -100 + i * 90
        y0 = 60 + (i % 3) * 70
        x1 = x0 + 420
        y1 = y0 + 220
        dd.rounded_rectangle((x0, y0, x1, y1), radius=40, outline=(255, 255, 255, 40), width=2)
    for i in range(5):
        cx, cy, r = 120 + i * 160, 180 + (i % 2) * 220, 60 + i * 18
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 55), width=3)
    detail = detail.filter(ImageFilter.GaussianBlur(radius=1.5))
    img = Image.alpha_composite(img, detail)

    # Subtle vignette
    vignette = Image.new("L", (width, height), 0)
    vd = ImageDraw.Draw(vignette)
    vd.ellipse((-120, -120, width + 120, height + 120), fill=255)
    vignette = vignette.filter(ImageFilter.GaussianBlur(radius=80))
    dark = Image.new("RGBA", (width, height), (0, 0, 0, 120))
    img.paste(dark, (0, 0), Image.eval(vignette, lambda p: 255 - p))
    return img


def main() -> None:
    width, height = 900, 560
    root = tk.Tk()
    root.title("Liquid Glass Button Demo")
    root.geometry(f"{width}x{height}")
    root.resizable(False, False)

    bg_image = make_background(width, height)
    bg_photo = ImageTk.PhotoImage(bg_image)

    # Canvas holds the background so we can place "floating" glass buttons on top.
    canvas = tk.Canvas(root, width=width, height=height, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)
    canvas.create_image(0, 0, image=bg_photo, anchor="nw")

    # Title text drawn on the canvas
    canvas.create_text(
        width // 2, 72,
        text="Liquid Glass Buttons",
        fill="#F8FAFC",
        font=("DejaVu Sans", 28, "bold"),
    )
    canvas.create_text(
        width // 2, 108,
        text="Tkinter + Pillow  •  blurred backdrop • translucent tint • specular highlight • smooth hover/press",
        fill="#E2E8F0",
        font=("DejaVu Sans", 11),
    )

    status_var = tk.StringVar(value="Click a button")

    def on_click(name: str) -> None:
        status_var.set(f"Clicked: {name}")
        print(f"Button clicked: {name}")

    # Primary glass button
    btn1 = LiquidGlassButton(
        root,
        text="Continue",
        command=lambda: on_click("Continue"),
        width=220,
        height=54,
        corner_radius=22,
        font=("DejaVu Sans", 13, "bold"),
        text_color="#FFFFFF",
        tint=(255, 255, 255, 45),
        hover_tint=(255, 255, 255, 75),
        press_tint=(255, 255, 255, 100),
        border=(255, 255, 255, 120),
        blur_radius=12.0,
        backdrop=bg_image,
    )
    canvas.create_window(width // 2, 250, window=btn1)

    # Secondary / tinted variants
    btn2 = LiquidGlassButton(
        root,
        text="Original Recording",
        command=lambda: on_click("Original Recording"),
        width=210,
        height=50,
        corner_radius=18,
        font=("DejaVu Sans", 11, "bold"),
        text_color="#FFFFFF",
        tint=(239, 68, 68, 60),
        hover_tint=(239, 68, 68, 90),
        press_tint=(239, 68, 68, 115),
        border=(255, 255, 255, 110),
        blur_radius=10.0,
        backdrop=bg_image,
    )
    canvas.create_window(width // 2 - 130, 340, window=btn2)

    btn3 = LiquidGlassButton(
        root,
        text="Tracked Recording",
        command=lambda: on_click("Tracked Recording"),
        width=210,
        height=50,
        corner_radius=18,
        font=("DejaVu Sans", 11, "bold"),
        text_color="#FFFFFF",
        tint=(56, 189, 248, 58),
        hover_tint=(56, 189, 248, 88),
        press_tint=(56, 189, 248, 112),
        border=(255, 255, 255, 110),
        blur_radius=10.0,
        backdrop=bg_image,
    )
    canvas.create_window(width // 2 + 130, 340, window=btn3)

    # Disabled example
    btn4 = LiquidGlassButton(
        root,
        text="Disabled",
        command=lambda: on_click("Disabled (should not fire)"),
        width=160,
        height=44,
        corner_radius=16,
        font=("DejaVu Sans", 10, "bold"),
        text_color="#FFFFFF",
        tint=(255, 255, 255, 45),
        border=(255, 255, 255, 110),
        blur_radius=10.0,
        backdrop=bg_image,
        state="disabled",
    )
    canvas.create_window(width // 2, 420, window=btn4)

    status_label = tk.Label(
        root,
        textvariable=status_var,
        bg="#111827",
        fg="#E5E7EB",
        font=("DejaVu Sans", 10),
        padx=12,
        pady=8,
    )
    canvas.create_window(width // 2, 500, window=status_label)

    root.mainloop()


if __name__ == "__main__":
    main()
