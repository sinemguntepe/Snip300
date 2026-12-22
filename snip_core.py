"""Snip300 core: size calculation, warnings and saving at 300 dpi.

Presets for photographs (color or grayscale) at 300 dpi: single column 1063 px, full page 2244 px.
"""

from __future__ import annotations

import io
import os
from datetime import datetime
from pathlib import Path

from PIL import Image

from snip_i18n import fmt_decimal, t

DPI: int = 300
SINGLE_COLUMN_PX: int = 1063
FULL_PAGE_PX: int = 2244

# Language-independent id → target width (px). The name on screen is preset_label(id).
PRESETS: dict[str, int | None] = {
    "single": SINGLE_COLUMN_PX,
    "full": FULL_PAGE_PX,
    "original": None,
}

_FORMATS = {
    ".png": "PNG",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
}


def target_size(src_w: int, src_h: int, target_w: int | None) -> tuple[int, int]:
    """Output size: the width becomes the target, the aspect ratio is kept."""
    if target_w is None:
        return src_w, src_h
    return target_w, max(1, round(src_h * target_w / src_w))


def print_size_cm(w_px: int, h_px: int, dpi: int = DPI) -> tuple[float, float]:
    """Printed size (cm) at the given dpi."""
    return w_px / dpi * 2.54, h_px / dpi * 2.54


def preset_label(preset_id: str) -> str:
    """Name of the preset in the current language."""
    return t(f"preset.{preset_id}")


def warnings_for(src_w: int, target_w: int | None) -> list[str]:
    """Warnings to show to the user."""
    if target_w is None:
        if src_w < SINGLE_COLUMN_PX:
            return [t("warn.narrow", w=src_w, need=SINGLE_COLUMN_PX)]
        return []
    if target_w > src_w:
        return [t("warn.upscale", factor=fmt_decimal(target_w / src_w))]
    return []


def prepare_output(img: Image.Image, target_w: int | None) -> Image.Image:
    """Converts to RGB and resamples with Lanczos if needed."""
    out = img.convert("RGB") if img.mode != "RGB" else img
    size = target_size(out.width, out.height, target_w)
    if size != out.size:
        out = out.resize(size, Image.Resampling.LANCZOS)
    return out


def save_image(img: Image.Image, path: str | os.PathLike, dpi: int = DPI) -> None:
    """Saves the image as PNG/TIFF/JPEG by extension, with the given dpi (default 300)."""
    ext = Path(path).suffix.lower()
    fmt = _FORMATS.get(ext)
    if fmt is None:
        raise ValueError(t("err.bad_ext", ext=ext or t("err.no_ext")))
    if img.mode != "RGB":
        img = img.convert("RGB")
    options: dict = {"dpi": (dpi, dpi)}
    if fmt == "TIFF":
        options["compression"] = "raw"
    elif fmt == "JPEG":
        options.update(quality=95, subsampling=0)
    img.save(path, fmt, **options)


def default_filename(now: datetime, ext: str = ".png") -> str:
    return f"Snip300_{now:%Y-%m-%d_%H-%M-%S}{ext}"


def dib_bytes(img: Image.Image, dpi: int = DPI) -> bytes:
    """DIB bytes with dpi information for the Windows clipboard (CF_DIB), default 300."""
    buf = io.BytesIO()
    rgb = img.convert("RGB") if img.mode != "RGB" else img
    rgb.save(buf, "BMP", dpi=(dpi, dpi))
    return buf.getvalue()[14:]  # drop the BITMAPFILEHEADER
