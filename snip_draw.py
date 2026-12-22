"""Snip300 blank page window: shared markup part + status line (1000 dpi output).

Marking up a snip happens in the preview window (snip300.PreviewWindow).
"""

from __future__ import annotations

import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cairo

from snip_core import default_filename, print_size_cm
from snip_drawing import DRAWING_EXT, DRAWING_PATTERNS, Drawing, EmptyDrawingError, Text, export_geometry
from snip_i18n import fmt_decimal, get_language, in_own_language, t
from snip_markup import MarkupPanel
from snip_platform import CLIPBOARD_SUPPORTED, copy_image_to_clipboard
from snip_render import measure_text, render_image, save_drawing
from snip_theme import color, dark_title_bar

MIN_TEXT_PT = 7  # printed text below this size gives a warning
BLANK_VIEW_ASPECT = 0.6  # canvas height when first opened = width × 0.6 (design choice)


class DrawingWindow(tk.Toplevel):
    """Drawing on a blank page. Keeps the language it was opened in."""

    last_dir: str | None = None

    def __init__(self, master, drawing: Drawing | None = None):
        super().__init__(master)
        self.withdraw()  # hidden until layout and icon size settle, so it does not jump on opening
        self._lang = get_language()
        self.drawing = drawing or Drawing("blank")
        self._closed = False
        self.title(f"{t('app.title')} – {t('draw.title')}")
        self.protocol("WM_DELETE_WINDOW", self.close)
        w = min(1000, self.winfo_screenwidth() - 80)
        actions = (("open", "btn.open", self.open_dialog), ("copy", "btn.copy", self.copy_to_clipboard),
                   ("save", "btn.save", self.save_dialog))
        self.panel = MarkupPanel(self, self.drawing, on_change=self._update_status, lang=self._lang, actions=actions,
                                 initial_size=(w, round(w * BLANK_VIEW_ASPECT)))
        self.status_var = tk.StringVar()
        self.warning_var = tk.StringVar()
        row = ttk.Frame(self, padding=(10, 4, 10, 8))
        row.pack(side="bottom", fill="x")  # packed first: it stays visible when the window is made smaller
        self.panel.pack(fill="both", expand=True)
        status = ttk.Frame(row)
        status.pack(fill="x")
        ttk.Label(status, textvariable=self.status_var).pack(side="left")
        self.panel.zoom_bar(status).pack(side="right")
        self._warning = ttk.Label(row, textvariable=self.warning_var, foreground=color("warn"), wraplength=w)
        self._warning.pack(anchor="w")
        for letter, fn in (("s", self.save_dialog), ("o", self.open_dialog), ("c", self.copy_to_clipboard)):
            for seq in (f"<Control-{letter}>", f"<Control-{letter.upper()}>"):
                self.bind(seq, self.panel._key(fn))
        self.panel.text_size_var.trace_add("write", lambda *a: self._update_status())
        self._update_status()
        self.panel.settle_icons()
        dark_title_bar(self)
        self.deiconify()

    def apply_theme(self) -> None:
        """The light / dark mode changed."""
        self.panel.apply_theme()
        self._warning.configure(foreground=color("warn"))
        dark_title_bar(self)

    @property
    def page_var(self) -> tk.StringVar:
        return self.panel.page_var

    @in_own_language
    def _update_status(self) -> None:
        """Status line (output size or "drawing is empty") and the 7 pt warning."""
        try:
            geom = export_geometry(self.drawing, measure_text)
            cw, ch = print_size_cm(geom.width_px, geom.height_px, geom.dpi)
            self.status_var.set(t("draw.status", ow=geom.width_px, oh=geom.height_px, dpi=geom.dpi,
                                  cw=fmt_decimal(cw, 1), ch=fmt_decimal(ch, 1)))
        except EmptyDrawingError:
            self.status_var.set(t("draw.empty"))
        sizes = [self.panel.text_size_var.get()] + [s.size_pt for s in self.drawing.shapes if isinstance(s, Text)]
        small = min(sizes)
        self.warning_var.set(t("warn.small_text", size=f"{small:g}") if small < MIN_TEXT_PT else "")

    # --- save, open, copy ---------------------------------------------------------------------------

    @in_own_language
    def save_to(self, path: str) -> bool:
        """Writes the image file (PNG/TIFF/JPG/PDF) and a .snip300 drawing file of the same name next to it."""
        self.panel.finish_text()
        try:
            save_drawing(self.drawing, path)
        except EmptyDrawingError:
            self.status_var.set(t("draw.empty"))
            return False
        except (OSError, ValueError, MemoryError, cairo.Error) as exc:
            messagebox.showerror(t("err.save_title"), str(exc), parent=self)
            return False
        try:
            Path(path).with_suffix(DRAWING_EXT).write_text(self.drawing.to_json(), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror(t("err.save_title"), str(exc), parent=self)
            return False
        self.drawing.mark_saved()
        DrawingWindow.last_dir = os.path.dirname(os.path.abspath(path))
        self.status_var.set(t("status.saved", name=os.path.basename(path)))
        return True

    @in_own_language
    def save_dialog(self) -> None:
        self.panel.finish_text()  # also save the text being typed
        if not self.drawing.shapes:
            self.status_var.set(t("draw.empty"))
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title=t("dlg.save_drawing"),
            initialdir=DrawingWindow.last_dir,
            initialfile=default_filename(datetime.now()),
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("TIFF", "*.tif *.tiff"), ("JPEG", "*.jpg *.jpeg"), ("PDF", "*.pdf")],
        )
        if path:
            self.save_to(path)

    @in_own_language
    def open_from(self, path: str) -> bool:
        """Opens a saved blank page drawing in this window; on failure shows a message and changes nothing."""
        try:
            drawing = Drawing.from_json(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("err.open_title"), f"{t('err.bad_drawing')}\n\n{exc}", parent=self)
            return False
        if drawing.mode != "blank":
            messagebox.showerror(t("err.open_title"), t("err.open_in_main"), parent=self)
            return False
        if not self._confirm_discard():
            return False
        self.drawing = drawing
        self.panel.set_drawing(drawing)
        DrawingWindow.last_dir = os.path.dirname(os.path.abspath(path))
        return True

    @in_own_language
    def open_dialog(self) -> None:
        path = filedialog.askopenfilename(parent=self, title=t("dlg.open_drawing"), initialdir=DrawingWindow.last_dir,
                                          filetypes=[(t("filetype.drawing"), DRAWING_PATTERNS)])
        if path:
            self.open_from(path)

    @in_own_language
    def copy_to_clipboard(self) -> None:
        """Puts the image that would be saved on the clipboard (1000 dpi in the DIB header)."""
        if not CLIPBOARD_SUPPORTED:
            return
        self.panel.finish_text()  # also copy the text being typed
        try:
            geom = export_geometry(self.drawing, measure_text)
            copy_image_to_clipboard(render_image(self.drawing), hwnd=int(self.wm_frame(), 16), dpi=geom.dpi)
        except EmptyDrawingError:
            self.status_var.set(t("draw.empty"))
            return
        except (OSError, MemoryError, cairo.Error) as exc:
            messagebox.showerror(t("err.copy_title"), str(exc), parent=self)
            return
        self.status_var.set(t("status.copied"))

    @in_own_language
    def _confirm_discard(self) -> bool:
        """Asks if there are unsaved marks (Save / Don't save / Cancel). True if it may continue."""
        self.panel.finish_text()
        if not self.drawing.is_dirty:
            return True
        answer = messagebox.askyesnocancel(t("ask.unsaved_title"), t("ask.unsaved_body"), parent=self)
        if answer is None:
            return False
        if answer:
            self.save_dialog()
            return not self.drawing.is_dirty  # do not continue if saving was cancelled
        return True

    def close(self) -> bool:
        """Asks if there are unsaved marks. True if it closed."""
        if self._closed:
            return True
        if not self._confirm_discard():
            return False
        self._closed = True
        self.destroy()
        return True
