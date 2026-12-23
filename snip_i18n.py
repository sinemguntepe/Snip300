"""Snip300 texts (English only).

All texts on screen come from the table here. The program has one language; the language functions
(set_language, use_language, in_own_language) remain so that existing calls keep working.
"""

from __future__ import annotations

import functools
from collections.abc import Iterator
from contextlib import contextmanager

LANGUAGES: tuple[str, ...] = ("en",)

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "app.title": "Snip300",
        "preview.suffix": "preview",
        "preview.output_width": "Output width (300 dpi)",
        "preview.info": "Snip: {w} × {h} px  →  Output: {ow} × {oh} px, {dpi} dpi  ({cw} × {ch} cm)"
        "  ·  scale {ratio}×",
        "btn.save": "Save  (Ctrl+S)",
        "btn.copy": "Copy  (Ctrl+C)",
        "btn.new_snip": "New snip  (Ctrl+N)",
        "btn.new": "＋ New",
        "main.mode": "Mode:",
        "main.delay": "Delay (s):",
        "main.hint": "Drag to select an area · Esc or click: cancel",
        "main.hint_hotkey": "Alt+S: full screen, also from other programs",
        "mode.rect": "Rectangle",
        "mode.full": "Full screen",
        "preset.single": "Single column (90 mm)",
        "preset.full": "Full page (190 mm)",
        "preset.original": "Original size",
        "preset.a4p": "A4 portrait",
        "preset.a4l": "A4 landscape",
        "preset.a3p": "A3 portrait",
        "preset.a3l": "A3 landscape",
        "dlg.save_title": "Save snip",
        "status.saved": "Saved: {name}",
        "status.copied": "Copied to clipboard",
        "err.save_title": "Couldn't save",
        "err.copy_title": "Couldn't copy to clipboard",
        "err.capture_title": "Couldn't capture the screen",
        "err.unexpected_title": "Unexpected error",
        "err.unexpected_body": "{name}: {exc}\n\nDetails: {log}",
        "err.log_unwritable": "(couldn't write the log file)",
        "err.bad_ext": "Unsupported file extension: {ext}",
        "err.no_ext": "(none)",
        "warn.narrow": "Width {w} px: less than the {need} px needed for a single column.",
        "warn.upscale": "The image will be enlarged {factor}×; enlarging adds no new detail. "
        "For a better result, zoom in on the source and capture again.",
        "clip.unsupported": "Copying to the clipboard is only supported on Windows.",
        "clip.alloc": "Couldn't allocate memory for the clipboard.",
        "clip.lock": "Couldn't lock the clipboard memory.",
        "clip.open": "Couldn't open the clipboard (another program may be using it).",
        "clip.write": "Couldn't write the image to the clipboard.",
        "draw.title": "drawing",
        "btn.draw": "Draw",
        "btn.annotate": "Draw on it",
        "tool.select": "Select  (drag a frame around several shapes · right-click a shape: bring to front / send to back)",
        "order.front": "Bring to front",
        "order.back": "Send to back",
        "tool.pen": "Pen",
        "tool.line": "Line (hold Shift: horizontal / vertical)",
        "tool.arrow": "Arrow (hold Shift: horizontal / vertical)",
        "tool.rect": "Rectangle",
        "tool.ellipse": "Ellipse",
        "tool.text": "Text",
        "draw.color": "Color",
        "draw.width": "Width",
        "draw.fill": "Fill (rectangle and ellipse)",
        "fill.label": "Fill",
        "fill.none": "No fill",
        "draw.text_size": "Text size",
        "btn.undo": "Undo  (Ctrl+Z)",
        "btn.redo": "Redo  (Ctrl+Y)",
        "btn.delete": "Delete  (Delete)",
        "btn.open": "Open  (Ctrl+O)",
        "draw.status": "Output: {ow} × {oh} px · {dpi} dpi · {cw} × {ch} cm",
        "draw.empty": "The drawing is empty",
        "warn.small_text": "Text size {size} pt: printed text should be at least 7 pt.",
        "warn.below_preset": "Width {w} px: less than the {need} px needed for {preset}; the image is not enlarged.",
        "dlg.save_drawing": "Save drawing",
        "dlg.open_drawing": "Open drawing",
        "filetype.drawing": "Editable drawing (Snip300)",
        "err.open_title": "Couldn't open",
        "dlg.open": "Open",
        "dlg.page_title": "Choose a page",
        "dlg.page": "This file has {n} pages. Page to open (1–{n}):",
        "filetype.all": "All supported files",
        "err.bad_picture": "This file isn't a readable PNG, JPEG, TIFF or PDF, or it's damaged or protected.",
        "err.too_large": "The picture is too large to open: {w} × {h} px.",
        "err.no_pdf": "Opening PDF files needs the Python package pypdfium2.",
        "err.bad_drawing": "This file isn't a Snip300 drawing, or it's damaged.",
        "tool.highlighter": "Highlighter",
        "tool.eraser": "Eraser",
        "btn.clear_all": "Clear all",
        "btn.rotate": "Rotate page 90° clockwise (A4 and A3)",
        "draw.page": "Page size",
        "draw.angle": "Text angle, clockwise · or drag the round handle of the selected text (Shift: 15° steps)",
        "theme.light": "Light mode",
        "theme.dark": "Dark mode",
        "draw.dash": "Line style",
        "dash.solid": "Solid",
        "dash.dashed": "Dashed",
        "dash.dotted": "Dotted",
        "draw.font": "Font",
        "color.other": "More…",
        "text.hint": "Enter: done · Shift+Enter: new line · Esc: cancel",
        "ask.unsaved_title": "Unsaved marks",
        "ask.unsaved_body": "You have unsaved marks. Save them?",
        "err.open_in_main": "This drawing is on a snip; open it with Open in the main window.",
        "tool.crop": "Crop",
        "crop.apply": "Crop (Enter)",
        "crop.cancel": "Cancel (Esc)",
        "zoom.in": "Zoom in (mouse wheel up)",
        "zoom.out": "Zoom out (mouse wheel down)",
        "zoom.level": "Zoom: 100% = one snip pixel per screen pixel · type a percentage and press Enter · "
        "Ctrl+E: fit to window",
        "zoom.level_page": "Zoom: 100% = about the printed size · type a percentage and press Enter · "
        "Ctrl+E: fit to window",
        "zoom.open_page": "This page always fills the window width; choose A4 or A3 to zoom",
    },
}

_current: str = "en"


def set_language(lang: str) -> None:
    """Changes the current language; ValueError for an unknown one."""
    global _current
    if lang not in LANGUAGES:
        raise ValueError(f"Unknown language: {lang!r}")
    _current = lang


def get_language() -> str:
    return _current


@contextmanager
def use_language(lang: str) -> Iterator[None]:
    """Changes the language for the duration of the block; goes back on exit, also after an error."""
    previous = _current
    set_language(lang)
    try:
        yield
    finally:
        set_language(previous)


def in_own_language(method):
    """Runs a window method in the language the window was opened in (`self._lang`)."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with use_language(self._lang):
            return method(self, *args, **kwargs)

    return wrapper


def t(key: str, **fields) -> str:
    """Text in the current language; {field} placeholders are filled from fields."""
    return STRINGS[_current][key].format(**fields)


def fmt_decimal(value: float, digits: int = 2) -> str:
    """Decimal number with a point as separator (e.g. 3.54)."""
    return f"{value:.{digits}f}"
