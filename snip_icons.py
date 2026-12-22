"""Snip300 icons and tooltips: the icons are drawn by the program with Pillow (no external files or licences).
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk

TOOLS: tuple[str, ...] = ("select", "pen", "highlighter", "line", "arrow", "rect", "ellipse", "text", "eraser",
                          "crop")  # crop is shown only on a snip
# Save / Copy / Open / New: action buttons in the toolbar
ICON_NAMES: tuple[str, ...] = TOOLS + ("undo", "redo", "clear", "rotate", "save", "copy", "open", "new",
                                       "sun", "moon")

_SS = 4  # drawn 4 times larger and reduced, for smooth edges
HIGHLIGHT_YELLOW = "#ffd60a"


def _poly(d: ImageDraw.ImageDraw, s: float, pts, **kw) -> None:
    d.polygon([(x * s, y * s) for x, y in pts], **kw)


def _line(d: ImageDraw.ImageDraw, s: float, pts, w: float, fill) -> None:
    d.line([(x * s, y * s) for x, y in pts], fill=fill, width=max(1, round(w * s)), joint="curve")


def _box(s: float, x0, y0, x1, y1):
    return (x0 * s, y0 * s, x1 * s, y1 * s)


def _draw(name: str, d: ImageDraw.ImageDraw, s: float, c: str) -> None:
    w = 0.085  # basic line width (relative to the icon size)
    if name == "select":
        _poly(d, s, [(0.25, 0.10), (0.25, 0.84), (0.42, 0.67), (0.55, 0.92), (0.67, 0.86),
                     (0.54, 0.61), (0.77, 0.61)], fill=c)
    elif name == "pen":
        _line(d, s, [(0.36, 0.64), (0.82, 0.18)], 0.17, c)
        _poly(d, s, [(0.14, 0.86), (0.24, 0.60), (0.40, 0.76)], fill=c)
    elif name == "highlighter":
        d.rounded_rectangle(_box(s, 0.10, 0.80, 0.90, 0.94), radius=0.05 * s, fill=HIGHLIGHT_YELLOW)
        _line(d, s, [(0.42, 0.56), (0.84, 0.14)], 0.24, c)
        _poly(d, s, [(0.20, 0.72), (0.28, 0.50), (0.48, 0.70)], fill=c)
    elif name == "line":
        _line(d, s, [(0.16, 0.84), (0.84, 0.16)], w, c)
    elif name == "arrow":
        _line(d, s, [(0.16, 0.84), (0.66, 0.34)], w, c)
        _poly(d, s, [(0.86, 0.14), (0.56, 0.24), (0.76, 0.44)], fill=c)
    elif name == "rect":
        d.rectangle(_box(s, 0.14, 0.24, 0.86, 0.76), outline=c, width=round(w * s))
    elif name == "ellipse":
        d.ellipse(_box(s, 0.10, 0.22, 0.90, 0.78), outline=c, width=round(w * s))
    elif name == "text":
        d.rectangle(_box(s, 0.18, 0.16, 0.82, 0.30), fill=c)
        d.rectangle(_box(s, 0.43, 0.16, 0.57, 0.86), fill=c)
    elif name == "eraser":
        _poly(d, s, [(0.14, 0.62), (0.54, 0.22), (0.86, 0.54), (0.46, 0.94)], fill="#d9d9d9",
              outline=c, width=round(0.06 * s))
        _poly(d, s, [(0.14, 0.62), (0.34, 0.42), (0.66, 0.74), (0.46, 0.94)], fill=c)
    elif name in ("undo", "redo"):
        d.arc(_box(s, 0.20, 0.30, 0.84, 0.92), start=180, end=360, fill=c, width=round(w * s))
        _poly(d, s, [(0.06, 0.52), (0.36, 0.52), (0.21, 0.76)], fill=c)
    elif name == "rotate":  # a page and a clockwise arrow
        d.rectangle(_box(s, 0.10, 0.42, 0.56, 0.92), outline=c, width=round(w * s))
        d.arc(_box(s, 0.24, 0.12, 0.84, 0.72), start=250, end=360, fill=c, width=round(w * s))
        _poly(d, s, [(0.64, 0.42), (0.96, 0.42), (0.80, 0.66)], fill=c)
    elif name == "clear":
        d.rectangle(_box(s, 0.16, 0.20, 0.84, 0.29), fill=c)
        d.rectangle(_box(s, 0.38, 0.11, 0.62, 0.21), outline=c, width=round(0.06 * s))
        _poly(d, s, [(0.24, 0.33), (0.76, 0.33), (0.70, 0.92), (0.30, 0.92)], outline=c, width=round(w * s))
        for x in (0.41, 0.59):
            _line(d, s, [(x, 0.43), (x, 0.82)], 0.06, c)
    elif name == "save":
        d.rectangle(_box(s, 0.14, 0.14, 0.86, 0.86), outline=c, width=round(w * s))
        d.rectangle(_box(s, 0.30, 0.14, 0.66, 0.38), fill=c)
        d.rectangle(_box(s, 0.28, 0.55, 0.72, 0.86), outline=c, width=round(0.06 * s))
    elif name == "copy":
        d.rectangle(_box(s, 0.34, 0.12, 0.88, 0.66), outline=c, width=round(w * s))
        d.rectangle(_box(s, 0.12, 0.34, 0.66, 0.88), fill="#ffffff", outline=c, width=round(w * s))
    elif name == "open":
        _poly(d, s, [(0.10, 0.24), (0.40, 0.24), (0.48, 0.34), (0.90, 0.34), (0.90, 0.84), (0.10, 0.84)],
              outline=c, width=round(w * s))
        _line(d, s, [(0.10, 0.46), (0.90, 0.46)], 0.06, c)
    elif name == "new":
        d.rectangle(_box(s, 0.44, 0.14, 0.56, 0.86), fill=c)
        d.rectangle(_box(s, 0.14, 0.44, 0.86, 0.56), fill=c)
    elif name == "sun":  # switch to light mode
        d.ellipse(_box(s, 0.32, 0.32, 0.68, 0.68), fill=c)
        for k in range(8):
            ux, uy = math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)
            _line(d, s, [(0.5 + 0.27 * ux, 0.5 + 0.27 * uy), (0.5 + 0.42 * ux, 0.5 + 0.42 * uy)], w, c)
    elif name == "moon":  # switch to dark mode: a shifted circle is cut out of a circle
        d.ellipse(_box(s, 0.14, 0.14, 0.86, 0.86), fill=c)
        d.ellipse(_box(s, 0.36, 0.06, 0.96, 0.66), fill=(0, 0, 0, 0))
    elif name == "crop":
        _line(d, s, [(0.28, 0.06), (0.28, 0.72), (0.94, 0.72)], w, c)
        _line(d, s, [(0.06, 0.28), (0.72, 0.28), (0.72, 0.94)], w, c)
    else:
        raise KeyError(name)


def make_icon(name: str, size: int, color: str = "#202020") -> Image.Image:
    """`size` × `size` RGBA icon with a transparent background. KeyError for an unknown name."""
    if name not in ICON_NAMES:
        raise KeyError(name)
    big = size * _SS
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    _draw(name, ImageDraw.Draw(img), big, color)
    if name == "redo":
        img = ImageOps.mirror(img)
    return img.resize((size, size), Image.Resampling.LANCZOS)


def swatch(color: str | None, size: int) -> Image.Image:
    """Color box: filled square with a thin gray edge; None (no fill): white with a red diagonal line."""
    img = Image.new("RGBA", (size, size), color or "#ffffff")
    if color is None:
        ImageDraw.Draw(img).line((0, size - 1, size - 1, 0), fill="#d62828", width=max(2, size // 9))
    ImageDraw.Draw(img).rectangle((0, 0, size - 1, size - 1), outline="#808080")
    return img


def dash_sample(dash: str, width: int, height: int, color: str = "#202020") -> Image.Image:
    """Sample line for the line style menu (solid / dashed / dotted)."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = height // 2
    lw = max(2, height // 4)
    if dash == "solid":
        d.line((2, y, width - 3, y), fill=color, width=lw)
    elif dash == "dashed":
        x = 2
        while x < width - 3:
            d.line((x, y, min(x + 3 * lw, width - 3), y), fill=color, width=lw)
            x += 5 * lw
    elif dash == "dotted":
        x = 2 + lw / 2
        while x < width - 3:
            d.ellipse((x - lw / 2, y - lw / 2, x + lw / 2, y + lw / 2), fill=color)
            x += 2 * lw
    else:
        raise KeyError(dash)
    return img


def icon_size(widget: tk.Misc) -> int:
    """Icon size by Windows scaling: 20 px at 100%, 25 px at 125%."""
    return round(20 * float(widget.tk.call("tk", "scaling")) / (96 / 72))


class Tooltip:
    """Small delayed description when the mouse is over a widget; disappears on leaving or clicking."""

    def __init__(self, widget: tk.Misc, text_fn: Callable[[], str], delay_ms: int = 500):
        self.widget = widget
        self.text_fn = text_fn
        self.delay_ms = delay_ms
        self.window: tk.Toplevel | None = None
        self.label: tk.Label | None = None
        self._after = None
        widget.bind("<Enter>", lambda e: self._schedule(), add="+")
        widget.bind("<Leave>", lambda e: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda e: self.hide(), add="+")

    def _schedule(self) -> None:
        self._cancel()
        self._after = self.widget.after(self.delay_ms, self.show)

    def _cancel(self) -> None:
        if self._after is not None:
            self.widget.after_cancel(self._after)
            self._after = None

    def show(self) -> None:
        self._cancel()
        if self.window is not None:
            return
        x = self.widget.winfo_rootx() + 8
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        self.window.wm_geometry(f"+{x}+{y}")
        self.label = tk.Label(self.window, text=self.text_fn(), background="#ffffe0", foreground="#202020",
                              relief="solid", borderwidth=1, padx=6, pady=2)
        self.label.pack()

    def hide(self) -> None:
        self._cancel()
        if self.window is not None:
            self.window.destroy()
            self.window = None


# --- logo -------------------------------------------------------------------------------------------
# White background, red scissors and dashed line, "300 dpi". Simplified at small
# sizes: 24–47 px without "dpi", below 24 px only the dashed line + "300".

LOGO_ICO_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)
LOGO_FONT = "arialbd.ttf"  # Arial Bold on Windows; otherwise Pillow's own font
_L = 1024  # the logo is drawn at this size and reduced
_RED, _DARK, _BORDER = (214, 40, 40), (33, 37, 41), (210, 214, 220)


def _logo_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(LOGO_FONT, size)
    except OSError:
        return ImageFont.load_default(size)


def _logo_text(d: ImageDraw.ImageDraw, text: str, color, size: int, cy: float) -> None:
    font = _logo_font(size)
    x0, y0, x1, y1 = d.textbbox((0, 0), text, font=font)
    d.text(((_L - (x1 - x0)) / 2 - x0, cy - (y1 - y0) / 2 - y0), text, font=font, fill=color)


def _logo_scissors(d: ImageDraw.ImageDraw, cx: float, cy: float, k: float) -> None:
    """Open scissors facing right; (cx, cy) pivot, k scale."""
    def p(x, y):
        return cx + x * k, cy + y * k

    for sy in (-1, 1):
        tip = p(250, -sy * 70)
        d.polygon([p(-10, -sy * 14), p(-10, sy * 14), tip], fill=_RED)
        d.polygon([p(-10, sy * 4), p(40, -sy * 34), tip], fill=_RED)
        ring, r = p(-150, sy * 70), 52 * k
        d.line([p(0, 0), p(-100, sy * 52)], fill=_RED, width=round(30 * k))
        d.ellipse((ring[0] - r, ring[1] - r, ring[0] + r, ring[1] + r), outline=_RED, width=round(24 * k))
    d.ellipse((cx - 13 * k, cy - 13 * k, cx + 13 * k, cy + 13 * k), fill=_RED)


def _logo_dashes(d: ImageDraw.ImageDraw, x0: float, x1: float, y: float, w: int, dash: int, gap: int) -> None:
    x = x0
    while x < x1:
        d.line([(x, y), (min(x + dash, x1), y)], fill=_RED, width=w)
        x += dash + gap


def make_logo(size: int) -> Image.Image:
    """Snip300 logo, size × size RGBA."""
    img = Image.new("RGBA", (_L, _L), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    border = 12 if size >= 48 else 28 if size >= 24 else 36
    d.rounded_rectangle((32, 32, _L - 32, _L - 32), radius=200, fill="white", outline=_BORDER, width=border)
    if size >= 48:
        _logo_scissors(d, 330, 250, 1.0)
        _logo_dashes(d, 600, 880, 250, 22, 48, 34)
        _logo_text(d, "300", _DARK, 300, 560)
        _logo_text(d, "dpi", _RED, 150, 770)
    elif size >= 24:
        _logo_scissors(d, 360, 260, 1.25)
        _logo_text(d, "300", _DARK, 420, 650)
    else:
        _logo_dashes(d, 150, 874, 230, 70, 110, 65)
        _logo_text(d, "300", _DARK, 470, 620)
    return img.resize((size, size), Image.LANCZOS)


def save_logo_files(folder: str | Path) -> tuple[Path, Path]:
    """Writes a 512 px PNG for the README and a multi-size ICO for the shortcut / .exe (each size drawn on its own)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    png, ico = folder / "snip300.png", folder / "snip300.ico"
    make_logo(512).save(png)
    images = [make_logo(s) for s in LOGO_ICO_SIZES]
    images[-1].save(ico, format="ICO", sizes=[(s, s) for s in LOGO_ICO_SIZES], append_images=images[:-1])
    return png, ico


def apply_logo(window: tk.Misc) -> list[ImageTk.PhotoImage]:
    """Window and taskbar icon (also for every window opened later)."""
    photos = [ImageTk.PhotoImage(make_logo(s), master=window) for s in (256, 48, 32, 16)]
    window.iconphoto(True, *photos)
    return photos  # the caller keeps them so that Tk does not drop the images


if __name__ == "__main__":  # py -3 snip_icons.py → makes the logo files in assets/ again
    for path in save_logo_files(Path(__file__).with_name("assets")):
        print(path)
