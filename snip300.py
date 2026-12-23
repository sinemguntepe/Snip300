"""Snip300 — 300 dpi screen snipping tool.

Saves the selected screen area at 300 dpi for article figures
(single column 1063 px, full page 2244 px).
"""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import cairo
from PIL import Image, ImageTk

from snip_core import (
    DPI,
    PRESETS,
    default_filename,
    prepare_output,
    preset_label,
    print_size_cm,
    target_size,
    warnings_for,
)
from snip_draw import DrawingWindow
from snip_drawing import Drawing
from snip_i18n import fmt_decimal, get_language, in_own_language, t
from snip_icons import Tooltip, apply_logo, icon_size, make_icon
from snip_markup import MAX_IMAGE_ZOOM, MarkupPanel
from snip_open import PictureFile, is_picture, open_filetypes
from snip_platform import (
    ALT_S,
    CLIPBOARD_SUPPORTED,
    ESC,
    Hotkey,
    copy_image_to_clipboard,
    crop_region,
    enable_dpi_awareness,
    grab_virtual_screen,
    list_monitors,
    monitor_at,
    normalize_rect,
    set_app_user_model_id,
    window_enabled,
)
from snip_render import render_image, save_drawing, save_filetypes
from snip_theme import (
    apply_mica,
    color,
    dark_title_bar,
    is_dark,
    load_mode,
    remove_mica,
    save_mode,
    set_theme,
)

MODES: tuple[str, ...] = ("rect", "full")  # language-independent ids; the name on screen is t("mode.<id>")
DELAYS = (0, 3, 5, 10)
HOTKEY_POLL_MS = 50  # how often an Alt+S or Esc press is polled
MIN_SELECTION_PX = 5  # this size or smaller counts as a click and cancels


def preview_max(screen_w: int, screen_h: int) -> tuple[int, int]:
    """Largest size of the preview picture; it must fit on the screen together with the window buttons
    (e.g. not end up under the taskbar on a 1366 × 768 laptop)."""
    return min(960, screen_w - 80), max(200, min(600, screen_h - 270))


class SelectionOverlay(tk.Toplevel):
    """Selecting a rectangle with the mouse on the frozen screen."""

    def __init__(self, master, image: Image.Image, origin: tuple[int, int], on_done):
        super().__init__(master)
        self._origin = origin
        self._on_done = on_done
        self._start: tuple[int, int] | None = None
        self._finished = False
        w, h = image.size
        self._size = (w, h)

        self.overrideredirect(True)
        self.geometry(f"{w}x{h}+{origin[0]}+{origin[1]}")
        self.attributes("-topmost", True)

        self._photo = ImageTk.PhotoImage(image)
        self.canvas = tk.Canvas(self, width=w, height=h, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_image(0, 0, image=self._photo, anchor="nw")
        self._dims = [
            self.canvas.create_rectangle(0, 0, 0, 0, fill="black", stipple="gray50", width=0)
            for _ in range(4)
        ]
        self._outline = self.canvas.create_rectangle(0, 0, 0, 0, outline="#ff3030", width=2, state="hidden")
        self._label_bg = self.canvas.create_rectangle(0, 0, 0, 0, fill="black", width=0, state="hidden")
        self._label = self.canvas.create_text(0, 0, anchor="nw", fill="white", state="hidden")
        self._set_dim(0, 0, 0, 0)

        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<ButtonPress-3>", lambda e: self._finish(None))
        for widget in (self, self.canvas):
            widget.bind("<Escape>", lambda e: self._finish(None))
        self.after_idle(self._grab_focus)
        # Windows may refuse the focus to this window; Esc must cancel then too.
        self._esc = Hotkey(ESC)
        self._esc_job = None
        if self._esc.active:
            self._poll_esc()

    def _poll_esc(self):
        if self._esc.pressed.is_set():
            self._finish(None)
        elif not self._finished:
            self._esc_job = self.after(HOTKEY_POLL_MS, self._poll_esc)

    def destroy(self):
        if self._esc_job is not None:
            self.after_cancel(self._esc_job)
        self._esc.stop()
        super().destroy()

    def _grab_focus(self):
        try:
            self.focus_force()
            self.canvas.focus_set()
        except tk.TclError:
            pass

    def _set_dim(self, left, top, right, bottom):
        """Darkens everything outside the selection (canvas coordinates)."""
        w, h = self._size
        boxes = [
            (0, 0, w, top),
            (0, bottom, w, h),
            (0, top, left, bottom),
            (right, top, w, bottom),
        ]
        if right <= left or bottom <= top:
            boxes = [(0, 0, w, h), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0)]
        for item, box in zip(self._dims, boxes):
            self.canvas.coords(item, *box)

    def _press(self, event):
        self._start = (event.x, event.y)
        self._update(event.x, event.y)

    def _move(self, event):
        if self._start is not None:
            self._update(event.x, event.y)

    def _update(self, x, y):
        left, top, right, bottom = normalize_rect(*self._start, x, y)
        self._set_dim(left, top, right, bottom)
        self.canvas.coords(self._outline, left, top, right, bottom)
        self.canvas.itemconfigure(self._outline, state="normal")
        self.canvas.itemconfigure(self._label, text=f"{right - left} × {bottom - top} px", state="normal")
        self.canvas.coords(self._label, right + 8, bottom + 8)
        bbox = self.canvas.bbox(self._label)
        if bbox:
            self.canvas.coords(self._label_bg, bbox[0] - 3, bbox[1] - 2, bbox[2] + 3, bbox[3] + 2)
            self.canvas.itemconfigure(self._label_bg, state="normal")
            self.canvas.tag_raise(self._label)

    def _release(self, event):
        if self._start is None:
            return
        left, top, right, bottom = normalize_rect(*self._start, event.x, event.y)
        if right - left <= MIN_SELECTION_PX or bottom - top <= MIN_SELECTION_PX:
            self._finish(None)
            return
        ox, oy = self._origin
        self._finish((left + ox, top + oy, right + ox, bottom + oy))

    def _finish(self, rect):
        if self._finished:
            return
        self._finished = True
        self._on_done(rect)


class PreviewWindow(tk.Toplevel):
    """Preview = markup window: tools at the top right after the snip; output width and information below.

    It keeps the language it was opened in; a language change applies from the next preview on.
    """

    last_dir: str | None = None

    def __init__(self, master, image: Image.Image, on_new, on_close, drawing: Drawing | None = None):
        super().__init__(master)
        self.withdraw()  # hidden until layout and icon size settle, so it does not jump on opening
        self.image = image
        self.drawing = drawing or Drawing("image", image.convert("RGB"), next(iter(PRESETS)))
        self._on_new = on_new
        self._on_close = on_close
        self._closed = False
        self._lang = get_language()  # the window keeps this language
        self.title(f"{t('app.title')} – {t('preview.suffix')}")
        self.protocol("WM_DELETE_WINDOW", self.close)

        pw, ph = preview_max(self.winfo_screenwidth(), self.winfo_screenheight())
        bw, bh = self.drawing.background.size
        scale = min(pw / bw, ph / bh, MAX_IMAGE_ZOOM)
        actions = (("copy", "btn.copy", self.copy_to_clipboard), ("save", "btn.save", self.save_dialog))
        self.panel = MarkupPanel(self, self.drawing, on_change=self._refresh, lang=self._lang, actions=actions,
                                 initial_size=(max(1, round(bw * scale)), max(1, round(bh * scale))),
                                 lead_actions=(("new", "btn.new_snip", self.new_capture),))

        bottom = ttk.Frame(self, padding=(10, 4, 10, 8))
        bottom.pack(side="bottom", fill="x")  # packed first: it stays visible when the window is made smaller
        self.panel.pack(fill="both", expand=True)
        presets = ttk.LabelFrame(bottom, text=t("preview.output_width"))
        presets.pack(fill="x")
        self.preset_var = tk.StringVar(value=self.drawing.preset)  # preset id
        for preset_id, px in PRESETS.items():
            label = f"{preset_label(preset_id)} – {px} px" if px else preset_label(preset_id)
            ttk.Radiobutton(presets, text=label, value=preset_id, variable=self.preset_var).pack(
                side="left", padx=6, pady=4
            )
        self.info_var = tk.StringVar()
        self.warning_var = tk.StringVar()
        self.status_var = tk.StringVar()
        row = ttk.Frame(bottom)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, textvariable=self.info_var).pack(side="left")
        self.panel.zoom_bar(row).pack(side="right")
        ttk.Label(row, textvariable=self.status_var).pack(side="right", padx=10)
        self._warning = ttk.Label(bottom, textvariable=self.warning_var, foreground=color("warn"), wraplength=900)
        self._warning.pack(anchor="w")

        for letter, fn in (("s", self.save_dialog), ("c", self.copy_to_clipboard), ("n", self.new_capture)):
            for seq in (f"<Control-{letter}>", f"<Control-{letter.upper()}>"):
                self.bind(seq, self.panel._key(fn))  # while the text box is open the shortcut goes to the text

        self.panel.on_escape = self.close
        self.preset_var.trace_add("write", lambda *a: self._on_preset_change())
        self._refresh()
        self.panel.settle_icons()
        dark_title_bar(self)
        self.deiconify()
        self.lift()
        self.focus_force()

    def apply_theme(self) -> None:
        """The light / dark mode changed."""
        self.panel.apply_theme()
        self._warning.configure(foreground=color("warn"))
        dark_title_bar(self)

    def target_width(self) -> int | None:
        return PRESETS[self.preset_var.get()]

    def _on_preset_change(self) -> None:
        self.drawing.preset = self.preset_var.get()
        self.panel.redraw()  # the printed size (pt) of the marks depends on the output scale
        self._refresh()

    @in_own_language
    def _refresh(self):
        w, h = self.drawing.background.size  # current snip size after cropping
        tw = self.target_width()
        ow, oh = target_size(w, h, tw)
        cw, ch = print_size_cm(ow, oh)
        self.info_var.set(
            t(
                "preview.info",
                w=w,
                h=h,
                ow=ow,
                oh=oh,
                dpi=DPI,
                cw=fmt_decimal(cw, 1),
                ch=fmt_decimal(ch, 1),
                ratio=fmt_decimal(ow / w, 2),
            )
        )
        self.warning_var.set("\n".join(warnings_for(w, tw)))
        self.status_var.set("")

    def output_image(self) -> Image.Image:
        """The only path with or without marks: background at the chosen width, marks at that resolution."""
        return render_image(self.drawing)

    @in_own_language
    def save_to(self, path: str) -> bool:
        """Writes one file: PNG/TIFF/JPG/PDF, or an editable .snip300 drawing if that extension is chosen."""
        self.panel.finish_text()
        self.panel.apply_crop()  # save what is shown: the darkened part is cut off
        try:
            save_drawing(self.drawing, path)
        except (OSError, ValueError, MemoryError, cairo.Error) as exc:
            messagebox.showerror(t("err.save_title"), str(exc), parent=self)
            return False
        self.drawing.mark_saved()
        PreviewWindow.last_dir = os.path.dirname(os.path.abspath(path))
        self.status_var.set(t("status.saved", name=os.path.basename(path)))
        return True

    @in_own_language
    def save_dialog(self):
        self.panel.finish_text()
        path = filedialog.asksaveasfilename(
            parent=self,
            title=t("dlg.save_title"),
            initialdir=PreviewWindow.last_dir,
            initialfile=default_filename(datetime.now()),
            defaultextension=".png",
            filetypes=save_filetypes(),
        )
        if path:
            self.save_to(path)

    @in_own_language
    def copy_to_clipboard(self):
        if not CLIPBOARD_SUPPORTED:
            return
        self.panel.finish_text()
        self.panel.apply_crop()  # same as saving: a pending crop is applied first
        try:
            copy_image_to_clipboard(self.output_image(), hwnd=int(self.wm_frame(), 16))
        except (OSError, MemoryError, cairo.Error) as exc:
            messagebox.showerror(t("err.copy_title"), str(exc), parent=self)
            return
        self.status_var.set(t("status.copied"))

    @in_own_language
    def _confirm_discard(self) -> bool:
        """Asks if there are unsaved marks. True if the window may close."""
        self.panel.finish_text()
        if not self.drawing.is_dirty:
            return True
        answer = messagebox.askyesnocancel(t("ask.unsaved_title"), t("ask.unsaved_body"), parent=self)
        if answer is None:
            return False
        if answer:
            self.save_dialog()
            return not self.drawing.is_dirty  # stays open if saving was cancelled
        return True

    def new_capture(self):
        if self.close(restore=False):
            self._on_new()

    def close(self, restore: bool = True) -> bool:
        """Closes the window; asks if there are unsaved marks. True if it closed."""
        if self._closed:
            return True
        if not self._confirm_discard():
            return False
        self._closed = True
        self.destroy()
        self._on_close(restore)
        return True


class App:
    """Main window: New / Draw / Open buttons at the top, mode and delay below."""

    def __init__(self, root: tk.Tk, grab=grab_virtual_screen, monitors=list_monitors):
        self.root = root
        self.logo_photos = apply_logo(root)  # window and taskbar icon
        self.grab = grab
        self.monitors = monitors
        self.overlay: SelectionOverlay | None = None
        self.preview: PreviewWindow | None = None
        self.hotkey: Hotkey | None = None
        self._capture_job = None  # pending capture (no second capture while the delay is counting)

        root.resizable(False, False)
        # The "Mica." styles show the Windows 11 Mica background in the dark theme; without Mica they look normal.
        frame = ttk.Frame(root, padding=10, style="Mica.TFrame")
        frame.pack()
        # Compact layout, two stacked rows: buttons at the top, mode and delay below.
        buttons = ttk.Frame(frame, style="Mica.TFrame")
        buttons.grid(row=0, column=0, sticky="ew")
        self._new_btn = ttk.Button(buttons, command=self.new_capture)
        self._draw_btn = ttk.Button(buttons, command=self.open_drawing)
        self._open_btn = ttk.Button(buttons, command=self.open_dialog)
        for col, btn in enumerate((self._new_btn, self._draw_btn, self._open_btn)):
            buttons.columnconfigure(col, weight=1, uniform="btn")  # buttons of equal width
            btn.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 4, 0))
        options = ttk.Frame(frame, style="Mica.TFrame")
        options.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        # Labels are padded: on Mica the text background shows as a light gray box and should look tidy.
        self._mode_label = ttk.Label(options, style="Mica.TLabel", padding=(8, 4))
        self._mode_label.grid(row=0, column=0)
        self.mode_var = tk.StringVar()  # Combobox label; the id is mode_id()
        self._mode_box = ttk.Combobox(options, textvariable=self.mode_var, state="readonly", width=12)
        self._mode_box.grid(row=0, column=1, padx=(4, 10))
        self._delay_label = ttk.Label(options, style="Mica.TLabel", padding=(8, 4))
        self._delay_label.grid(row=0, column=2)
        self.delay_var = tk.IntVar(value=0)
        ttk.Combobox(options, textvariable=self.delay_var, values=DELAYS, state="readonly", width=4).grid(
            row=0, column=3, padx=(4, 0)
        )
        options.columnconfigure(4, weight=1)
        self._theme_btn = ttk.Button(options, style="Bar.TButton", command=self.toggle_theme)
        self._theme_btn.grid(row=0, column=4, sticky="e", padx=(8, 0))
        Tooltip(self._theme_btn, lambda: t("theme.light" if is_dark() else "theme.dark"))
        self._draw_theme_icon()
        self._hint_label = ttk.Label(frame, foreground=color("hint"), justify="left", style="Mica.TLabel",
                                     padding=(8, 6))
        self._hint_label.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.relabel(MODES[0])
        self.mica = apply_mica(root)
        root.bind("<Control-n>", lambda e: self.new_capture())
        root.bind("<Control-N>", lambda e: self.new_capture())
        root.bind("<Control-o>", lambda e: self.open_dialog())
        root.bind("<Control-O>", lambda e: self.open_dialog())
        # An unexpected error must not stay silent behind a hidden main window (pyw has no console).
        root.report_callback_exception = self._report_error

    def _draw_theme_icon(self) -> None:
        """The button shows the mode it switches to: a sun in dark mode, a moon in light mode."""
        self._theme_icon = ImageTk.PhotoImage(make_icon("sun" if is_dark() else "moon", icon_size(self.root),
                                                        color("icon")), master=self.root)
        self._theme_btn.configure(image=self._theme_icon)

    def toggle_theme(self) -> None:
        """Light ↔ dark mode; open windows change too (snip_theme) and the choice is kept for the next start."""
        mode = "light" if is_dark() else "dark"
        if not set_theme(self.root, mode):
            return  # no sv-ttk: only one look
        save_mode(mode)
        self._draw_theme_icon()
        self._hint_label.configure(foreground=color("hint"))
        self.mica = apply_mica(self.root)
        if not self.mica:
            remove_mica(self.root)
            dark_title_bar(self.root)

    def relabel(self, mode_id: str | None = None) -> None:
        """Writes all texts of the main window; the selected mode is kept."""
        mode_id = mode_id or self.mode_id()
        self.root.title(t("app.title"))
        self._new_btn.configure(text=t("btn.new"))
        self._draw_btn.configure(text=t("btn.draw"))
        self._open_btn.configure(text=t("btn.open"))
        self._mode_label.configure(text=t("main.mode"))
        self._mode_box.configure(values=[t(f"mode.{m}") for m in MODES])
        self.set_mode(mode_id)
        self._delay_label.configure(text=t("main.delay"))
        self._hint_label.configure(text=t("main.hint"))

    def open_drawing(self) -> DrawingWindow:
        """Opens a drawing window with a blank page."""
        return DrawingWindow(self.root)

    def open_file(self, path: str):
        """Opens a .snip300 drawing or a picture; a blank page drawing gets its own window, the rest the preview."""
        if is_picture(path):
            image = self._read_picture(path)
            return image and self._show_drawing(Drawing("image", image, "original"))  # no resizing unless chosen
        try:
            drawing = Drawing.from_json(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("err.open_title"), f"{t('err.bad_drawing')}\n\n{exc}", parent=self.root)
            return None
        if drawing.mode == "image":
            return self._show_drawing(drawing)
        return DrawingWindow(self.root, drawing=drawing)

    def _show_drawing(self, drawing: Drawing) -> PreviewWindow | None:
        if self.preview is not None and not self.preview.close(restore=False):
            return None  # "Cancel" was chosen for unsaved marks
        self.preview = PreviewWindow(self.root, drawing.background, on_new=self.new_capture,
                                     on_close=self._on_preview_closed, drawing=drawing)
        return self.preview

    def _read_picture(self, path: str) -> Image.Image | None:
        """The picture in the file; asks for the page if there are several. None on an error or "Cancel"."""
        try:
            file = PictureFile(path)
            try:
                number = 1
                if file.pages > 1:
                    number = simpledialog.askinteger(t("dlg.page_title"), t("dlg.page", n=file.pages),
                                                     parent=self.root, initialvalue=1, minvalue=1,
                                                     maxvalue=file.pages)
                return file.page(number) if number else None
            finally:
                file.close()
        except (OSError, ValueError, MemoryError, RuntimeError) as exc:
            messagebox.showerror(t("err.open_title"), str(exc) or type(exc).__name__, parent=self.root)
            return None

    def open_dialog(self) -> None:
        path = filedialog.askopenfilename(parent=self.root, title=t("dlg.open"),
                                          filetypes=open_filetypes())
        if path:
            self.open_file(path)

    def set_mode(self, mode_id: str) -> None:
        self.mode_var.set(t(f"mode.{mode_id}"))

    def mode_id(self) -> str:
        """Language-independent id of the label selected in the combobox."""
        for m in MODES:
            if t(f"mode.{m}") == self.mode_var.get():
                return m
        return MODES[0]

    def _report_error(self, exc_type, exc, tb):
        log_path = os.path.join(tempfile.gettempdir(), "snip300_error.log")
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n")
                f.write("".join(traceback.format_exception(exc_type, exc, tb)))
        except OSError:
            log_path = t("err.log_unwritable")
        if self.overlay is not None:
            try:
                self.overlay.destroy()
            except tk.TclError:
                pass
            self.overlay = None
        self.root.deiconify()
        messagebox.showerror(
            t("err.unexpected_title"),
            t("err.unexpected_body", name=exc_type.__name__, exc=exc, log=log_path),
            parent=self.root,
        )

    def start_hotkey(self, hotkey: Hotkey) -> None:
        """Binds Alt+S to full screen capture; if the shortcut is not available the hint does not mention it."""
        self.hotkey = hotkey
        if hotkey.active:
            self._hint_label.configure(text=f"{t('main.hint')}\n{t('main.hint_hotkey')}")
            self._poll_hotkey()

    def _poll_hotkey(self) -> None:
        self.root.after(HOTKEY_POLL_MS, self._poll_hotkey)  # first: an error during capture must not stop the polling
        if self.hotkey.pressed.is_set():
            self.hotkey.pressed.clear()
            self.capture_full_screen()

    def capture_full_screen(self) -> None:
        """Alt+S: captures the monitor under the mouse pointer, whatever mode and delay are selected."""
        windows = [w for w in (self.root, self.preview) if w is not None]
        if all(window_enabled(int(w.wm_frame(), 16)) for w in windows):  # no capture while a dialog is open
            self.new_capture(mode="full", delay_s=0)

    def new_capture(self, mode: str | None = None, delay_s: int | None = None):
        """New snip; without `mode` and `delay_s` the choices in the main window apply."""
        if self.overlay is not None or self._capture_job is not None:
            return
        if self.preview is not None and not self.preview.close(restore=False):
            return  # "Cancel" was chosen for unsaved marks
        self.root.withdraw()
        seconds = int(self.delay_var.get()) if delay_s is None else delay_s
        delay_ms = seconds * 1000 + 250  # short wait for the window to disappear
        self._capture_job = self.root.after(delay_ms, self._capture, mode or self.mode_id())

    def _capture(self, mode: str):
        self._capture_job = None
        try:
            img, origin = self.grab()
        except Exception as exc:  # tell the user if the capture fails
            self.root.deiconify()
            messagebox.showerror(t("err.capture_title"), str(exc), parent=self.root)
            return
        if mode == "full":
            m = monitor_at(self.root.winfo_pointerxy(), self.monitors())
            rect = (m["left"], m["top"], m["left"] + m["width"], m["top"] + m["height"])
            self._open_preview(crop_region(img, origin, rect))
        else:
            self.overlay = SelectionOverlay(self.root, img, origin, lambda r: self._on_selection(img, origin, r))

    def _on_selection(self, img, origin, rect):
        if self.overlay is not None:
            self.overlay.destroy()
            self.overlay = None
        if rect is None:
            self.root.deiconify()
            return
        self._open_preview(crop_region(img, origin, rect))

    def _open_preview(self, image):
        self.preview = PreviewWindow(self.root, image, on_new=self.new_capture, on_close=self._on_preview_closed)

    def _on_preview_closed(self, restore: bool):
        self.preview = None
        if restore:
            self.root.deiconify()


def main() -> None:
    enable_dpi_awareness()  # must come BEFORE the Tk window
    set_app_user_model_id("Snip300.App")  # Snip300 logo in the taskbar instead of Python's
    root = tk.Tk()
    set_theme(root, load_mode())  # without sv-ttk: the standard look
    app = App(root)
    hotkey = Hotkey(ALT_S)
    app.start_hotkey(hotkey)
    try:
        root.mainloop()
    finally:
        hotkey.stop()


if __name__ == "__main__":
    main()
