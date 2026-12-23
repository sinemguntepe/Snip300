"""Opening PNG, JPEG, TIFF and PDF files as a picture for the preview window."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from snip_core import DPI
from snip_drawing import DRAWING_PATTERNS
from snip_i18n import t

PICTURE_EXTS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".pdf")
MAX_PIXELS = 200_000_000  # an A3 page of this program at 1000 dpi has 193 million (design choice)
_FORMATS = ("PNG", "JPEG", "TIFF")


class PictureError(ValueError):
    """The file cannot be opened as a picture; the text is shown to the user."""


def open_filetypes() -> list[tuple[str, str]]:
    """File types of the Open dialog in the main window; the first one shows all of them."""
    pictures = [("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"), ("TIFF", "*.tif *.tiff"), ("PDF", "*.pdf")]
    every = " ".join([DRAWING_PATTERNS] + [patterns for _, patterns in pictures])
    return [(t("filetype.all"), every), (t("filetype.drawing"), DRAWING_PATTERNS), *pictures]


def is_picture(path: str | os.PathLike) -> bool:
    return Path(path).suffix.lower() in PICTURE_EXTS


def _check_size(width: float, height: float) -> None:
    if width * height > MAX_PIXELS:
        raise PictureError(t("err.too_large", w=round(width), h=round(height)))


def _to_rgb(im: Image.Image) -> Image.Image:
    """RGB as the picture looks on white paper: transparent parts white, 16-bit gray scaled to 8 bits."""
    if im.mode.startswith("I;16") or im.mode == "I":
        return im.convert("I").point(lambda v: v * (1 / 256)).convert("L").convert("RGB")
    if im.has_transparency_data:
        rgba = im.convert("RGBA")
        paper = Image.new("RGB", im.size, "white")
        paper.paste(rgba, mask=rgba.getchannel("A"))
        return paper
    return im.convert("RGB")


class PictureFile:
    """An opened picture file: number of pages and one page as an RGB picture."""

    def __init__(self, path: str | os.PathLike):
        self._pdf = None
        if Path(path).suffix.lower() == ".pdf":
            self._open_pdf(path)
        else:
            self._open_image(path)

    def _open_image(self, path) -> None:
        limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None  # own limit: _check_size
        try:
            self._image = Image.open(path, formats=_FORMATS)
        except UnidentifiedImageError as exc:
            raise PictureError(t("err.bad_picture")) from exc
        finally:
            Image.MAX_IMAGE_PIXELS = limit
        self.pages = getattr(self._image, "n_frames", 1)

    def _open_pdf(self, path) -> None:
        try:
            import pypdfium2
        except ImportError as exc:
            raise PictureError(t("err.no_pdf")) from exc
        data = Path(path).read_bytes()
        try:
            self._pdf = pypdfium2.PdfDocument(data)
            self._pdf.init_forms()  # filled form fields are drawn too
            self.pages = len(self._pdf)
        except pypdfium2.PdfiumError as exc:
            raise PictureError(t("err.bad_picture")) from exc
        if not self.pages:
            raise PictureError(t("err.bad_picture"))

    def page(self, number: int = 1) -> Image.Image:
        """Page `number` (from 1). PDF pages are drawn at 300 dpi; other pictures keep their pixels."""
        if self._pdf is not None:
            page = self._pdf[number - 1]
            width, height = (v / 72 * DPI for v in page.get_size())
            _check_size(width, height)
            # The library rounds up: 1063.0001 would become 1064 px.
            scale = DPI / 72 * (max(1, round(width)) - 0.01) / width
            return page.render(scale=scale).to_pil().convert("RGB")
        try:
            self._image.seek(number - 1)
            _check_size(*self._image.size)
            return _to_rgb(ImageOps.exif_transpose(self._image))
        except (SyntaxError, EOFError, Image.DecompressionBombError) as exc:  # Pillow reports some damaged files this way
            raise PictureError(t("err.bad_picture")) from exc

    def close(self) -> None:
        (self._pdf or self._image).close()
