"""Snip300 shared markup part: toolbar with icons + canvas.

The preview window (on a snip) and the blank page window use it. The picture on screen is drawn by cairo
(snip_render.render_view), the same code as for the files; Tk shows the temporary line while dragging.
"""

from __future__ import annotations

import copy
import math
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import replace
from tkinter import colorchooser, ttk

from PIL import ImageTk

from snip_core import preset_label
from snip_drawing import (
    DASHES,
    FONTS,
    PAGE_SIZES_MM,
    Drawing,
    Ellipse,
    Line,
    Pen,
    Rect,
    Style,
    Text,
    arrow_head,
    hit,
    inside,
    moved,
    pt_to_units,
    straightened,
    text_box,
    text_corners,
    turned_text,
)
from snip_i18n import fmt_decimal, get_language, in_own_language, t, use_language
from snip_icons import HIGHLIGHT_YELLOW, TOOLS, Tooltip, dash_sample, icon_size, make_icon, swatch
from snip_render import measure_text, render_view
from snip_theme import color, rgb, style_menu

PALETTE = ("#000000", "#d62828", "#1f5fbf", "#2a9d3f", "#f08c00", "#ffd60a", "#7a3fbf", "#ffffff")
PEN_WIDTHS_PT = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0)
HL_WIDTHS_PT = (2.0, 4.0, 8.0, 12.0)  # highlighter widths (pt)
TEXT_SIZES_PT = (6, 7, 8, 9, 10, 12, 14)
TEXT_ANGLES = (0, 45, 90, 135, 180, 225, 270, 315)  # text angles in the menu (clockwise degrees)
# Handle for turning a text (design choices): distance from the frame, radius, grab margin (screen pixels)
HANDLE_GAP_PX, HANDLE_R_PX, HANDLE_GRAB_PX = 24, 6, 10
TURN_STEP_DEG = 15  # step while Shift is held
TURN_SNAP_DEG = 3  # snaps when this close to a right angle
MAX_IMAGE_ZOOM = 2.0  # a small snip is enlarged at most 2 times on screen (design choice)
# Mouse wheel zoom in the snip preview (design choices; only the view on screen, the output does not change):
ZOOM_STEP = 1.25  # one notch of the wheel
MAX_VIEW_ZOOM = 16.0  # screen pixels / snip pixel
MAX_ZOOM_OF_FIT = 16.0  # on an A4 / A3 page: at most this many times the fitted size
MIN_ZOOM_OF_FIT = 0.25  # zooms out to at most a quarter of the fitted size
HIT_TOL_PX = 4
SHIFT_MASK = 0x0001  # the Shift key in a Tk event state
MIN_DRAG_PX = 2
REDRAW_DELAY_MS = 50
MAX_ICON_SCALE = 1.35  # icons grow at most this much in a large window
BLANK_BOTTOM_MARGIN_MM = 10.0  # scrolling space kept below the drawing on a blank page (design choice)
SELECTION = "#1f6fd1"
STROKE_TOOLS = ("pen", "line", "arrow", "rect", "ellipse")
MARK_TOOLS = STROKE_TOOLS + ("highlighter", "text")
FILLS = (None, *PALETTE)  # fill menu; None: no fill

# An action: (icon name, tooltip text key, callback), e.g. ("save", "btn.save", window.save_dialog)
Action = tuple[str, str, Callable[[], None]]


def icon_scale(window_width: int) -> float:
    """Icon scale: 1 for a window ≤ 900 px, 1.35 for ≥ 1600 px, linear in between."""
    if window_width <= 900:
        return 1.0
    if window_width >= 1600:
        return MAX_ICON_SCALE
    return 1.0 + (MAX_ICON_SCALE - 1.0) * (window_width - 900) / 700


def _editor_background(text_color: str) -> str:
    """Background of the text box: white like the page; dark gray for a light text color (always readable)."""
    r, g, b = (int(text_color[i : i + 2], 16) for i in (1, 3, 5))
    return "#404040" if 0.299 * r + 0.587 * g + 0.114 * b > 160 else "#ffffff"  # ITU-R BT.601 luma


class MarkupPanel(ttk.Frame):
    """Toolbar + canvas. Keeps the language it was opened in."""

    def __init__(self, master, drawing: Drawing, on_change: Callable[[], None] | None = None,
                 lang: str | None = None, actions: Sequence[Action] = (), initial_size: tuple[int, int] = (800, 500),
                 lead_actions: Sequence[Action] = ()):
        super().__init__(master)
        self._lang = lang or get_language()
        self.drawing = drawing
        self.on_change = on_change or (lambda: None)
        image_mode = drawing.mode == "image"
        self.tool_var = tk.StringVar(value="select" if image_mode else "pen")
        self.pen_color = "#d62828" if image_mode else "#000000"
        self.fill_color: str | None = None  # fill of rectangles and ellipses; None: not filled
        self.pen_width_var = tk.DoubleVar(value=1.0)
        self.dash_var = tk.StringVar(value="solid")
        self.hl_color = HIGHLIGHT_YELLOW
        self.hl_width_var = tk.DoubleVar(value=8.0)
        self.font_var = tk.StringVar(value=FONTS[0])
        self.text_size_var = tk.IntVar(value=8)
        self.angle_var = tk.IntVar(value=0)
        self.page_var = tk.StringVar(value=drawing.preset)
        self.selection: tuple[int, ...] = ()  # indexes of the selected shapes
        self._own_style: dict | None = None  # style of the drawing tool while it shows that of a selected shape
        self._text_editor: tk.Text | None = None
        self._text_window = None
        self._text_pos: tuple[float, float] | None = None
        self._editing_index: int | None = None
        self._drag: dict | None = None
        self.on_escape: Callable[[], object] | None = None  # Esc with nothing to cancel (preview: closes it)
        self._photo = None
        self._images: dict[str, ImageTk.PhotoImage] = {}
        self._redraw_job = None
        self._syncing = False
        self._shape_preview: dict[int, object] = {}  # index → shape while moving / turning
        self._idle_job = None  # while dragging, redraws are done once when idle
        self.pending_crop: tuple[int, int, int, int] | None = None  # source pixels: (x0, y0, x1, y1)
        self._icon_widgets: list[tuple[tk.Widget, str, str]] = []  # (button, icon name, image key)
        self.tool_buttons: dict[str, ttk.Radiobutton] = {}
        self.action_buttons: dict[str, ttk.Button] = {}
        self._zoom: float | None = None  # None: fit to window; otherwise the user's zoom
        self._zoom_bg = None  # background the zoom belongs to (back to fit when a crop / undo changes it)
        self._pan = (0.0, 0.0)  # top left corner of the zoomed picture (canvas pixels)
        self._pan_start: tuple[int, int, float, float] | None = None
        self.zoom_var = tk.StringVar(master=self)  # e.g. "53%"; what 100% means: _full_scale
        self.zoom_entry: ttk.Entry | None = None  # made by zoom_bar
        self.zoom_buttons: tuple = ()  # (−, percentage box, +)
        with use_language(self._lang):
            self._build_toolbar(actions, lead_actions)
        self._build_canvas(initial_size)
        self._style_vars = {"pen_width": self.pen_width_var, "dash": self.dash_var, "hl_width": self.hl_width_var,
                            "font": self.font_var, "text_size": self.text_size_var, "angle": self.angle_var}
        for name, var in self._style_vars.items():
            var.trace_add("write", lambda *a, name=name: self._on_style_change(name))
        self.page_var.trace_add("write", lambda *a: self._on_page_change())
        top = self.winfo_toplevel()
        top.bind("<Configure>", self._on_top_configure, add="+")
        for seq, action in (("<Control-z>", self.undo), ("<Control-Z>", self.undo), ("<Control-y>", self.redo),
                            ("<Control-Y>", self.redo), ("<Delete>", self.delete_selected),
                            ("<BackSpace>", self.delete_selected),
                            ("<Prior>", lambda: self.reorder_selected(front=True)),
                            ("<Next>", lambda: self.reorder_selected(front=False)),
                            ("<Control-e>", self.fit_view), ("<Control-E>", self.fit_view)):
            top.bind(seq, self._key(action), add="+")
        top.bind("<Return>", self._key(self.apply_crop), add="+")
        top.bind("<Escape>", self._key(self._escape), add="+")
        self._update_tool_controls()

    # --- layout -------------------------------------------------------------------------------------

    def _img(self, key: str, pil) -> ImageTk.PhotoImage:
        photo = ImageTk.PhotoImage(pil)
        self._images[key] = photo
        return photo

    def _tip(self, key: str) -> str:
        with use_language(self._lang):
            return t(key)

    def _icon(self, widget: tk.Widget, name: str, key: str) -> None:
        """Registers a button with an icon (redrawn when the window size changes) and returns its icon."""
        self._icon_widgets.append((widget, name, key))
        widget.configure(image=self._img(key, make_icon(name, self._icon_px, color("icon"))))

    def _build_toolbar(self, actions: Sequence[Action], lead_actions: Sequence[Action] = ()) -> None:
        n = icon_size(self)
        self._base_icon_px = n
        self._icon_px = n
        bar = ttk.Frame(self, padding=(6, 4))
        bar.pack(fill="x")
        for icon, key, cmd in lead_actions:  # e.g. New snip: at the far left
            b = ttk.Button(bar, command=cmd, style="Bar.TButton")
            self._icon(b, icon, f"act{icon}")
            b.pack(side="left", padx=1)
            Tooltip(b, lambda key=key: self._tip(key))
            self.action_buttons[icon] = b
        if lead_actions:
            ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        for tool in TOOLS:
            if tool == "crop" and self.drawing.mode != "image":
                continue  # the width of a blank page is fixed: no crop
            b = ttk.Radiobutton(bar, value=tool, variable=self.tool_var, style="Toolbutton",
                                command=lambda: self.set_tool(self.tool_var.get()))
            self._icon(b, tool, tool)
            b.pack(side="left", padx=1)
            Tooltip(b, lambda tool=tool: self._tip(f"tool.{tool}"))
            self.tool_buttons[tool] = b
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)

        self._color_btn = ttk.Menubutton(bar)
        menu = self._color_menu = tk.Menu(self._color_btn, tearoff=False)
        for c in PALETTE:
            menu.add_command(image=self._img(f"sw{c}", swatch(c, n)), command=lambda c=c: self.set_color(c))
        menu.add_separator()
        menu.add_command(label=t("color.other"), command=self.choose_other_color)
        self._menus = [menu]
        self._color_btn["menu"] = menu
        self._color_btn.pack(side="left", padx=(0, 4))
        Tooltip(self._color_btn, lambda: self._tip("draw.color"))

        self._dyn = ttk.Frame(bar)  # controls that depend on the selected tool
        self._dyn.pack(side="left")
        self._width_btn = ttk.Menubutton(self._dyn, width=7)
        self._width_menu = tk.Menu(self._width_btn, tearoff=False)
        self._width_btn["menu"] = self._width_menu
        self._menus.append(self._width_menu)
        Tooltip(self._width_btn, lambda: self._tip("draw.width"))
        self._dash_btn = ttk.Menubutton(self._dyn)
        menu = self._dash_menu = tk.Menu(self._dash_btn, tearoff=False)
        for d in DASHES:
            menu.add_radiobutton(image=self._img(f"dash{d}", dash_sample(d, 4 * n, n // 2, color("icon"))), variable=self.dash_var,
                                 value=d, label=t(f"dash.{d}"), compound="left")
        self._dash_btn["menu"] = menu
        self._menus.append(menu)
        Tooltip(self._dash_btn, lambda: self._tip("draw.dash"))
        self._fill_btn = ttk.Menubutton(self._dyn, text=t("fill.label"), compound="left")
        menu = self._fill_menu = tk.Menu(self._fill_btn, tearoff=False)
        for c in FILLS:
            menu.add_command(image=self._img(f"fill{c}", swatch(c, n)), command=lambda c=c: self.set_fill(c),
                             **({"label": t("fill.none"), "compound": "left"} if c is None else {}))
        menu.add_separator()
        menu.add_command(label=t("color.other"), command=self.choose_other_fill)
        self._fill_btn["menu"] = menu
        self._menus.append(menu)
        Tooltip(self._fill_btn, lambda: self._tip("draw.fill"))
        self._font_btn = ttk.Menubutton(self._dyn, width=15)
        menu = tk.Menu(self._font_btn, tearoff=False)
        for f in FONTS:
            menu.add_radiobutton(label=f, variable=self.font_var, value=f, font=(f, 10))
        self._font_btn["menu"] = menu
        self._menus.append(menu)
        Tooltip(self._font_btn, lambda: self._tip("draw.font"))
        self._size_btn = ttk.Menubutton(self._dyn, width=6)
        menu = tk.Menu(self._size_btn, tearoff=False)
        for s in TEXT_SIZES_PT:
            menu.add_radiobutton(label=f"{s} pt", variable=self.text_size_var, value=s)
        self._size_btn["menu"] = menu
        self._menus.append(menu)
        Tooltip(self._size_btn, lambda: self._tip("draw.text_size"))
        self._angle_btn = ttk.Menubutton(self._dyn, width=5)
        menu = tk.Menu(self._angle_btn, tearoff=False)
        for a in TEXT_ANGLES:
            menu.add_radiobutton(label=f"{a}°", variable=self.angle_var, value=a)
        self._angle_btn["menu"] = menu
        self._menus.append(menu)
        Tooltip(self._angle_btn, lambda: self._tip("draw.angle"))

        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        for icon, key, cmd in (("undo", "btn.undo", lambda: self.undo()), ("redo", "btn.redo", lambda: self.redo()),
                               ("clear", "btn.clear_all", lambda: self.clear_all())):
            b = ttk.Button(bar, command=cmd, style="Bar.TButton")
            self._icon(b, icon, icon)
            b.pack(side="left", padx=1)
            Tooltip(b, lambda key=key: self._tip(key))
        if self.drawing.mode == "blank":
            self._rotate_btn = ttk.Button(bar, command=self.rotate_page, style="Bar.TButton")
            self._icon(self._rotate_btn, "rotate", "rotate")
            self._rotate_btn.pack(side="left", padx=1)
            Tooltip(self._rotate_btn, lambda: self._tip("btn.rotate"))
            self._page_btn = ttk.Menubutton(bar)
            menu = tk.Menu(self._page_btn, tearoff=False)
            for preset_id in PAGE_SIZES_MM:
                menu.add_radiobutton(label=preset_label(preset_id), variable=self.page_var, value=preset_id)
            self._page_btn["menu"] = menu
            self._menus.append(menu)
            self._page_btn.pack(side="left", padx=(8, 0))
            Tooltip(self._page_btn, lambda: self._tip("draw.page"))
        for icon, key, cmd in reversed(tuple(actions)):
            b = ttk.Button(bar, command=cmd, style="Bar.TButton")
            self._icon(b, icon, f"act{icon}")
            b.pack(side="right", padx=1)
            Tooltip(b, lambda key=key: self._tip(key))
            self.action_buttons[icon] = b
        menu = self._shape_menu = tk.Menu(self, tearoff=False)  # on right-clicking a shape
        menu.add_command(label=t("order.front"), accelerator="Page Up",
                         command=lambda: self.reorder_selected(front=True))
        menu.add_command(label=t("order.back"), accelerator="Page Down",
                         command=lambda: self.reorder_selected(front=False))
        menu.add_separator()
        menu.add_command(label=t("btn.delete"), accelerator="Delete", command=lambda: self.delete_selected())
        self._menus.append(menu)
        for menu in self._menus:
            style_menu(menu)

    @property
    def icon_px(self) -> int:
        return self._icon_px

    def _on_top_configure(self, event) -> None:
        """Resizes the icons at once when the window size changes, so the canvas is redrawn only once."""
        if event.widget is self.winfo_toplevel():
            self._rescale_icons()

    def _rescale_icons(self) -> None:
        """Redraws the icons for the window width."""
        if not self.winfo_exists():
            return
        self._set_icon_px(round(self._base_icon_px * icon_scale(self.winfo_toplevel().winfo_width())))

    def settle_icons(self) -> None:
        """Fixes the icon size before the window is shown.

        The icon size depends on the window width, and the window's own width depends on the icon size. The
        calculation is repeated while hidden, with the requested width, until it stops changing (at most 6 rounds).
        """
        top = self.winfo_toplevel()
        for _ in range(6):
            widths = {}
            for kind in ("text", "box"):  # the two widest states: icons on the right are never cut off
                self._update_tool_controls(kind)
                top.update_idletasks()
                widths[kind] = top.winfo_reqwidth()
            width = max(widths.values())
            if not self._set_icon_px(round(self._base_icon_px * icon_scale(width))):
                break
        # Fixed size: the window does not grow or shrink by itself when the icon size changes.
        top.geometry(f"{width}x{top.winfo_reqheight()}")
        self._update_tool_controls()

    def _set_icon_px(self, px: int) -> bool:
        """Redraws the icons at `px`; does nothing and returns False if the size did not change."""
        if px == self._icon_px:
            return False
        self._icon_px = px
        self._draw_icons()
        return True

    def apply_theme(self) -> None:
        """The light / dark mode changed: icons, menus and canvas in the new colors."""
        self.finish_text()  # the colors of an open text box would change too; the typed text is kept
        self._draw_icons()
        for menu in self._menus:
            style_menu(menu)
        self.canvas.configure(background=color("outside"))
        self.redraw()

    def _draw_icons(self) -> None:
        px = self._icon_px
        for widget, name, key in self._icon_widgets:
            widget.configure(image=self._img(key, make_icon(name, px, color("icon"))))
        for i, c in enumerate(PALETTE):
            self._color_menu.entryconfigure(i, image=self._img(f"sw{c}", swatch(c, px)))
        for i, c in enumerate(FILLS):
            self._fill_menu.entryconfigure(i, image=self._img(f"fill{c}", swatch(c, px)))
        for i, d in enumerate(DASHES):
            self._dash_menu.entryconfigure(i, image=self._img(f"dash{d}", dash_sample(d, 4 * px, px // 2,
                                                                                       color("icon"))))
        self._update_tool_controls()

    def _build_canvas(self, initial_size: tuple[int, int]) -> None:
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, width=initial_size[0], height=initial_size[1], background=color("outside"),
                                highlightthickness=0)
        if self.drawing.mode == "blank":
            bar = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
            self.canvas.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
        # Snip and A4 / A3 page: the wheel zooms in / out, dragging with the middle button moves the view.
        # Page of open height (90 / 190 mm): the wheel scrolls up and down.
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<ButtonPress-2>", self._pan_press)
        self.canvas.bind("<B2-Motion>", self._pan_motion)
        self.canvas.bind("<ButtonRelease-2>", lambda e: setattr(self, "_pan_start", None))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._schedule_redraw())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<ButtonPress-3>", self._open_shape_menu)
        self.canvas.bind("<Double-Button-1>", self._double_press)

    # --- scale and coordinates ----------------------------------------------------------------------

    def _view(self) -> tuple[float, int, int, int, int]:
        """(scale, x offset, y offset, picture width, picture height) in canvas pixels."""
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        size = self._bounds()
        if size is not None:
            bw, bh = size
            if self._zoom is not None and self._zoom_bg is not self._zoom_key():
                self._zoom = None  # a crop, an undo or a page change: fit again
            s = self._fit_scale() if self._zoom is None else self._zoom
            vw, vh = max(1, round(bw * s)), max(1, round(bh * s))
            # Centered if smaller than the canvas; if larger, the offset is limited so that no gap appears.
            ox = (cw - vw) // 2 if vw <= cw else min(0, max(cw - vw, round(self._pan[0])))
            oy = (ch - vh) // 2 if vh <= ch else min(0, max(ch - vh, round(self._pan[1])))
            return s, ox, oy, vw, vh
        s = max(1e-3, cw / self.drawing.page_size[0])
        bottom = max((self._bbox(sh)[3] for sh in self.drawing.shapes), default=0.0) + BLANK_BOTTOM_MARGIN_MM
        return s, 0, 0, cw, max(ch, round(bottom * s))

    @property
    def view_scale(self) -> float:
        return self._view()[0]

    def _bounds(self) -> tuple[float, float] | None:
        """Size of the snip (pixels) or of the A4 / A3 page (mm); None on a page of open height."""
        if self.drawing.mode == "image":
            return self.drawing.background.size
        w, h = self.drawing.page_size
        return None if h is None else (w, h)

    def _zoom_key(self):
        """What the zoom belongs to: the background of the snip or the id of the page."""
        return self.drawing.background if self.drawing.mode == "image" else self.drawing.preset

    def _fit_scale(self) -> float:
        """Scale at which the snip (at most MAX_IMAGE_ZOOM) or the A4 / A3 page fits the window."""
        bw, bh = self._bounds()
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        limit = MAX_IMAGE_ZOOM if self.drawing.mode == "image" else math.inf
        return max(1e-3, min(cw / bw, ch / bh, limit))

    def zoom_at(self, x: float, y: float, factor: float) -> None:
        """Zooms the view by `factor`, keeping the canvas point (x, y) in place."""
        self._zoom_to(x, y, self.view_scale * factor)

    def _zoom_to(self, x: float, y: float, scale: float) -> None:
        if self._bounds() is None:
            return
        self.finish_text()  # an open text box would stay at the old scale
        s, ox, oy, _, _ = self._view()
        fit = self._fit_scale()
        top = MAX_VIEW_ZOOM if self.drawing.mode == "image" else fit * MAX_ZOOM_OF_FIT
        new = min(top, max(fit * MIN_ZOOM_OF_FIT, scale))
        if new == s:
            return
        ux, uy = (x - ox) / s, (y - oy) / s  # point of the snip under the mouse pointer
        self._zoom, self._zoom_bg = new, self._zoom_key()
        self._pan = (x - ux * new, y - uy * new)
        self.redraw()

    def zoom_by(self, factor: float) -> None:
        """The + / − buttons at the bottom: zoom in / out around the center of the canvas."""
        self.zoom_at(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2, factor)

    def fit_view(self) -> None:
        """Ctrl+E: fits the snip or the page to the window again."""
        self._zoom, self._pan = None, (0.0, 0.0)
        self.redraw()

    def _full_scale(self) -> float:
        """Scale shown as 100%: one snip pixel per screen pixel; on a page its printed size (by Tk's screen dpi)."""
        return 1.0 if self.drawing.mode == "image" else self.winfo_fpixels("1m")

    def _show_zoom(self) -> None:
        """Writes the current zoom into the zoom box; a page of open height cannot be zoomed."""
        self.zoom_var.set(f"{round(self.view_scale / self._full_scale() * 100)}%")
        state = "disabled" if self._bounds() is None else "!disabled"
        for widget in self.zoom_buttons:
            widget.state([state])

    def zoom_bar(self, parent) -> ttk.Frame:
        """Zoom controls for the bottom of the window: − percentage +. The percentage can be typed."""
        frame = ttk.Frame(parent)
        zoom_out = ttk.Button(frame, text="−", width=2, style="Bar.TButton", command=lambda: self.zoom_by(1 / ZOOM_STEP))
        entry = self.zoom_entry = ttk.Entry(frame, textvariable=self.zoom_var, width=6, justify="center",
                                            takefocus=False)
        zoom_in = ttk.Button(frame, text="+", width=2, style="Bar.TButton", command=lambda: self.zoom_by(ZOOM_STEP))
        self.zoom_buttons = (zoom_out, entry, zoom_in)
        level = "zoom.level" if self.drawing.mode == "image" else "zoom.level_page"
        for widget, key in zip(self.zoom_buttons, ("zoom.out", level, "zoom.in")):
            widget.pack(side="left")
            Tooltip(widget, lambda key=key: self._tip("zoom.open_page" if self._bounds() is None else key))
        entry.bind("<FocusIn>", lambda e: entry.after_idle(entry.select_range, 0, "end"))
        entry.bind("<FocusOut>", lambda e: self._show_zoom())  # not confirmed with Enter: back to the real value
        entry.bind("<Return>", lambda e: self._leave_zoom_entry(self._apply_typed_zoom))
        entry.bind("<KP_Enter>", lambda e: self._leave_zoom_entry(self._apply_typed_zoom))
        entry.bind("<Escape>", lambda e: self._leave_zoom_entry())
        entry.bind("<Control-e>", lambda e: self._leave_zoom_entry(self.fit_view))
        self.winfo_toplevel().bind("<ButtonPress>", self._click_outside_zoom_entry, add="+")
        return frame

    def _apply_typed_zoom(self) -> None:
        """Applies the typed percentage (100, 100%, 62.5 or 62,5), limited to the allowed range."""
        try:
            percent = float(self.zoom_var.get().replace("%", "").replace(",", ".").strip())
        except ValueError:
            return
        if math.isfinite(percent) and percent > 0:
            self._zoom_to(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2,
                          percent / 100 * self._full_scale())

    def _leave_zoom_entry(self, action=None) -> str:
        if action is not None:
            action()
        self._show_zoom()
        self.winfo_toplevel().focus_set()  # window shortcuts work again
        return "break"

    def _click_outside_zoom_entry(self, event) -> None:
        if event.widget is not self.zoom_entry and str(self.tk.call("focus")) == str(self.zoom_entry):
            self.winfo_toplevel().focus_set()

    def _on_wheel(self, event) -> str:
        if self._bounds() is None:
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
            return "break"
        self.zoom_at(event.x, event.y, ZOOM_STEP if event.delta > 0 else 1 / ZOOM_STEP)
        return "break"

    def _pan_press(self, event) -> None:
        _, ox, oy, _, _ = self._view()
        self._pan_start = (event.x, event.y, ox, oy)

    def _pan_motion(self, event) -> None:
        if self._pan_start is None or self._zoom is None:
            return
        x, y, ox, oy = self._pan_start
        self._pan = (ox + event.x - x, oy + event.y - y)
        self.redraw()

    def _units(self, event) -> tuple[float, float]:
        s, ox, oy, _, _ = self._view()
        return (self.canvas.canvasx(event.x) - ox) / s, (self.canvas.canvasy(event.y) - oy) / s

    def _pt_px(self, pt: float) -> float:
        return pt_to_units(self.drawing, pt) * self.view_scale

    def _text_size(self, shape: Text) -> tuple[float, float]:
        """Unrotated size of the text, in drawing units."""
        w_pt, h_pt = measure_text(shape.text, shape.size_pt, shape.font)
        return pt_to_units(self.drawing, w_pt), pt_to_units(self.drawing, h_pt)

    def _bbox(self, shape) -> tuple[float, float, float, float]:
        """Box of the shape in drawing units (with half the line width and the text box)."""
        if isinstance(shape, Text):
            return text_box(shape, *self._text_size(shape))
        half = pt_to_units(self.drawing, shape.style.width_pt) / 2
        if isinstance(shape, Pen):
            xs, ys = [p[0] for p in shape.points], [p[1] for p in shape.points]
        elif isinstance(shape, Line):
            pts = [shape.p1, shape.p2]
            if shape.arrow:
                pts += list(arrow_head(shape.p1, shape.p2, 2 * half))
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        else:
            xs, ys = [shape.x0, shape.x1], [shape.y0, shape.y1]
        return min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half

    def set_drawing(self, drawing: Drawing) -> None:
        """Shows another drawing of the same kind (blank page → blank page) (Open)."""
        self.finish_text()
        self.cancel_crop()  # the pending box belonged to the old picture
        self._deselect()
        self.drawing = drawing
        self.page_var.set(drawing.preset)  # the trace writes the preset to the model, redraws and tells the owner
        self._update_tool_controls()
        self._changed()

    # --- tools and style ----------------------------------------------------------------------------

    def set_tool(self, tool_id: str) -> None:
        self.finish_text()
        self.cancel_crop()
        self._deselect()
        self.tool_var.set(tool_id)
        if tool_id == "text":
            self.angle_var.set(0)  # a new text starts straight; the angle of the last selected text is not kept
        self._update_tool_controls()
        self.redraw()

    def _current_color(self) -> str:
        return self.hl_color if self._style_kind() == "highlighter" else self.pen_color

    def _style_kind(self) -> str:
        """Which state the controls belong to: 'highlighter', 'text', 'stroke' or 'none'."""
        tool, shapes = self.tool_var.get(), self._selected_shapes()
        if shapes:
            if all(isinstance(s, Text) for s in shapes):
                return "text"
            return "highlighter" if all(isinstance(s, Pen) and s.highlighter for s in shapes) else "stroke"
        if tool == "highlighter":
            return "highlighter"
        if tool == "text":
            return "text"
        if tool in STROKE_TOOLS or tool == "select":
            return "stroke"
        return "none"

    def set_color(self, color: str) -> None:
        if self._style_kind() == "highlighter":
            self.hl_color = color
            self._on_style_change("hl_color")
        else:
            self.pen_color = color
            self._on_style_change("pen_color")

    def choose_other_color(self) -> None:
        color = colorchooser.askcolor(color=self._current_color(), parent=self)[1]
        if color:
            self.set_color(color)

    def _fill_applies(self) -> bool:
        """Whether to show the fill control: rectangle / ellipse tool, or a selected rectangle / ellipse."""
        shapes = self._selected_shapes()
        if shapes:
            return any(isinstance(s, (Rect, Ellipse)) for s in shapes)
        return self.tool_var.get() in ("rect", "ellipse")

    def set_fill(self, color: str | None) -> None:
        self.fill_color = color
        self._on_style_change("fill_color")

    def choose_other_fill(self) -> None:
        color = colorchooser.askcolor(color=self.fill_color or "#ffffff", parent=self)[1]
        if color:
            self.set_fill(color)

    def _stroke_style(self) -> Style:
        return Style(self.pen_color, float(self.pen_width_var.get()), self.dash_var.get())

    def _hl_style(self) -> Style:
        return Style(self.hl_color, float(self.hl_width_var.get()))

    @in_own_language
    def _update_tool_controls(self, kind: str | None = None) -> None:
        """Shows the color box and the width / line style / fill / font / size controls for the selected tool.

        With `kind` that state is shown (to calculate the window size): a _style_kind value or "box" (line with fill).
        """
        kind = kind or self._style_kind()
        self._color_btn.configure(image=self._img("current_color", swatch(self._current_color(), self._icon_px)))
        for w in (self._width_btn, self._dash_btn, self._fill_btn, self._font_btn, self._size_btn, self._angle_btn):
            w.pack_forget()
        if kind in ("stroke", "box", "highlighter"):
            widths, var = (HL_WIDTHS_PT, self.hl_width_var) if kind == "highlighter" else (PEN_WIDTHS_PT,
                                                                                          self.pen_width_var)
            self._width_menu.delete(0, "end")
            for w in widths:
                self._width_menu.add_radiobutton(label=f"{fmt_decimal(w, 1)} pt", variable=var, value=w)
            self._width_btn.configure(text=f"{fmt_decimal(var.get(), 1)} pt")
            self._width_btn.pack(side="left", padx=2)
            if kind != "highlighter":
                d = self.dash_var.get()
                self._dash_btn.configure(image=self._img(f"dashbtn{d}", dash_sample(d, 4 * self._icon_px,
                                                                              self._icon_px // 2, color("icon"))))
                self._dash_btn.pack(side="left", padx=2)
                if kind == "box" or self._fill_applies():
                    self._fill_btn.configure(image=self._img("current_fill", swatch(self.fill_color, self._icon_px)))
                    self._fill_btn.pack(side="left", padx=2)
        elif kind == "text":
            self._font_btn.configure(text=self.font_var.get())
            self._size_btn.configure(text=f"{self.text_size_var.get()} pt")
            self._font_btn.pack(side="left", padx=2)
            self._size_btn.pack(side="left", padx=2)
            self._angle_btn.configure(text=f"{self.angle_var.get()}°")
            self._angle_btn.pack(side="left", padx=2)
        if self.drawing.mode == "blank":
            self._page_btn.configure(text=preset_label(self.drawing.preset))
            self._rotate_btn.state(["!disabled" if self.drawing.can_rotate else "disabled"])

    def _style_state(self) -> dict:
        return {"pen_color": self.pen_color, "fill_color": self.fill_color, "hl_color": self.hl_color,
                **{name: var.get() for name, var in self._style_vars.items()}}

    def _restyled(self, shape, field: str):
        """Copy of the shape with one style field taken from the toolbar; the shape itself if it has no such field."""
        value = self._style_state()[field]
        if isinstance(shape, Text):
            if field == "angle":
                return shape if value == round(shape.angle) else turned_text(shape, value, *self._text_size(shape))
            name = {"pen_color": "color", "font": "font", "text_size": "size_pt"}.get(field)
            return replace(shape, **{name: float(value) if name == "size_pt" else value}) if name else shape
        if field == "fill_color":
            return replace(shape, fill=value) if isinstance(shape, (Rect, Ellipse)) else shape
        if isinstance(shape, Pen) and shape.highlighter:
            name = {"hl_color": "color", "hl_width": "width_pt"}.get(field)
        else:
            name = {"pen_color": "color", "pen_width": "width_pt", "dash": "dash"}.get(field)
        return replace(shape, style=replace(shape.style, **{name: value})) if name else shape

    def _on_style_change(self, field: str) -> None:
        """A style was chosen: it applies to the selected shapes and to the marks drawn next."""
        if self._syncing:
            return
        if self._own_style is not None and field != "angle":  # a new text starts straight
            self._own_style[field] = self._style_state()[field]
        if self._text_editor is None:
            shapes = self.drawing.shapes
            new = {i: self._restyled(shapes[i], field) for i in self.selection if i < len(shapes)}
            if any(shape != shapes[i] for i, shape in new.items()):
                self.drawing.replace_many(new)
                self._update_tool_controls()
                self._changed()
                return
        self._update_tool_controls()
        self.redraw()

    def _sync_toolbar(self, shape) -> None:
        """Copies the style of the selected shape to its pen (the next style change applies to that shape)."""
        self._syncing = True
        try:
            if isinstance(shape, Text):
                self.pen_color = shape.color
                self.font_var.set(shape.font)
                self.text_size_var.set(int(round(shape.size_pt)))
                self.angle_var.set(round(shape.angle) % 360)
            elif isinstance(shape, Pen) and shape.highlighter:
                self.hl_color = shape.style.color
                self.hl_width_var.set(shape.style.width_pt)
            else:
                self.pen_color = shape.style.color
                self.pen_width_var.set(shape.style.width_pt)
                self.dash_var.set(shape.style.dash)
                if isinstance(shape, (Rect, Ellipse)):
                    self.fill_color = shape.fill
        finally:
            self._syncing = False
        self._update_tool_controls()

    # --- select, move, delete, eraser, undo ---------------------------------------------------------

    @property
    def selected(self) -> int | None:
        """Index of the selected shape; None if none or several are selected."""
        return self.selection[0] if len(self.selection) == 1 else None

    @selected.setter
    def selected(self, i: int | None) -> None:
        self.selection = () if i is None else (i,)

    def _selected_shapes(self) -> list:
        return [self.drawing.shapes[i] for i in self.selection if i < len(self.drawing.shapes)]

    def _select(self, indices: Sequence[int]) -> None:
        """Selects these shapes. The tool does not change: a drawing tool gets its own style back in _deselect."""
        if self._own_style is None and self.tool_var.get() != "select":
            self._own_style = self._style_state()
        self.selection = tuple(indices)
        if self.selected is not None:
            self._sync_toolbar(self.drawing.shapes[self.selected])
        else:
            self._update_tool_controls()
        self.redraw()

    def _deselect(self) -> None:
        """Clears the selection and drops a drag in progress; a drawing tool gets its own style back."""
        self.selection = ()
        self._drag = None
        self._shape_preview = {}
        self.canvas.delete("preview")
        own, self._own_style = self._own_style, None
        if own is None:
            return
        self._syncing = True
        try:
            self.pen_color, self.fill_color, self.hl_color = own["pen_color"], own["fill_color"], own["hl_color"]
            for name, var in self._style_vars.items():
                var.set(own[name])
        finally:
            self._syncing = False
        self._update_tool_controls()

    def _key(self, action):
        """Window shortcut; while the text box or the zoom box is being typed in, the key goes there."""

        def handler(event):
            if self._text_editor is not None or (self.zoom_entry is not None and event.widget is self.zoom_entry):
                return None
            action()
            return "break"

        return handler

    def _hit_index(self, x: float, y: float, text_only: bool = False, scale: float | None = None,
                   interior: bool = False, filled: bool = True) -> int | None:
        """Index of the topmost shape at (x, y) in drawing units; tolerance of 4 px on screen.

        `interior`: if no line or text is hit, the rectangle / ellipse clicked inside (the smaller one if nested).
        `filled`: the inside of a filled shape belongs to it. Shapes hidden under a fill are never found.
        """
        around: list[tuple[float, int]] = []  # boxes around the point: (area, −index)
        tol = HIT_TOL_PX / (scale or self.view_scale)
        for i in range(len(self.drawing.shapes) - 1, -1, -1):
            shape = self.drawing.shapes[i]
            if text_only and not isinstance(shape, Text):
                continue
            size, width = None, 0.0
            if isinstance(shape, Text):
                size = self._text_size(shape)
            else:
                width = pt_to_units(self.drawing, shape.style.width_pt)
            if hit(shape, x, y, tol, size, width):
                return i
            if inside(shape, x, y):
                if interior or (filled and shape.fill):
                    around.append(((shape.x1 - shape.x0) * (shape.y1 - shape.y0), -i))
                if shape.fill:
                    break
        return -min(around)[1] if around else None

    def _clicked_shape(self, tool: str, x: float, y: float) -> int | None:
        """The shape clicked (without dragging) with a drawing tool.

        For the pen only the line itself counts, so that a dot can be placed inside a box. For the text tool only
        texts count, so that a text can be written inside a box.
        """
        boxes = tool in ("line", "arrow", "rect", "ellipse")
        return self._hit_index(x, y, text_only=tool == "text", interior=boxes, filled=boxes)

    # --- handle for turning a text ------------------------------------------------------------------

    def _handle(self, shape: Text) -> tuple[tuple[float, float], tuple[float, float]]:
        """Canvas position of the handle (connection point, center): above the text, or below if not visible there."""
        s, ox, oy, _, _ = self._view()
        pts = [(x * s + ox, y * s + oy) for x, y in text_corners(shape, *self._text_size(shape), pad=3 / s)]
        top, bottom = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in ((pts[0], pts[1]), (pts[2], pts[3]))]
        a = math.radians(shape.angle)
        up = (math.sin(a), -math.cos(a))
        result = None
        for base, sign in ((top, 1), (bottom, -1)):
            center = (base[0] + sign * HANDLE_GAP_PX * up[0], base[1] + sign * HANDLE_GAP_PX * up[1])
            result = result or (base, center)
            x, y = center[0] - self.canvas.canvasx(0), center[1] - self.canvas.canvasy(0)
            if (HANDLE_R_PX <= x <= self.canvas.winfo_width() - HANDLE_R_PX
                    and HANDLE_R_PX <= y <= self.canvas.winfo_height() - HANDLE_R_PX):
                return base, center
        return result

    def _on_handle(self, event) -> bool:
        i = self.selected
        if i is None or i >= len(self.drawing.shapes) or not isinstance(self.drawing.shapes[i], Text):
            return False
        x, y = self._handle(self.drawing.shapes[i])[1]
        return math.hypot(self.canvas.canvasx(event.x) - x, self.canvas.canvasy(event.y) - y) <= HANDLE_GRAB_PX

    def _turned(self, event, drag: dict) -> Text:
        """The text while its handle is dragged: whole degrees; snaps to right angles; Shift: 15° steps."""
        shape = self.drawing.shapes[drag["turn"]]
        w, h = self._text_size(shape)
        x0, y0, x1, y1 = text_box(shape, w, h)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        (ax, ay), (bx, by) = drag["start"], self._units(event)
        angle = shape.angle + math.degrees(math.atan2(by - cy, bx - cx) - math.atan2(ay - cy, ax - cx))
        right = 90 * round(angle / 90)
        if event.state & SHIFT_MASK:
            angle = TURN_STEP_DEG * round(angle / TURN_STEP_DEG)
        elif abs(angle - right) <= TURN_SNAP_DEG:
            angle = right
        return turned_text(shape, round(angle), w, h)

    def _sweep(self, a: tuple[float, float], b: tuple[float, float], found: set) -> None:
        """Eraser: samples the segment a–b at most 2 px apart and collects the shapes it touches."""
        scale = self.view_scale  # once: recalculating at every sample gets slow with many shapes
        step = 2 / scale
        n = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
        for k in range(n + 1):
            i = self._hit_index(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, scale=scale)
            if i is not None:
                found.add(i)

    def delete_selected(self) -> None:
        self.finish_text()
        if self._selected_shapes():
            self.drawing.delete_many(self.selection)
            self._deselect()
            self._update_tool_controls()
            self._changed()

    def reorder_selected(self, front: bool) -> None:
        """Moves the selected shapes to the front (Page Up) or the back (Page Down); they stay selected."""
        if self._drag is not None or not self._selected_shapes():
            return  # if the order changed while dragging, the drag would jump to another shape
        old, self.selection = self.selection, self.drawing.reorder_many(self.selection, front)
        if self.selection != old:
            self._changed()

    def _open_shape_menu(self, event) -> None:
        """Right-click: opens the menu (bring to front, send to back, delete) for the shape under the pointer.

        The shape becomes selected; if it is one of several selected shapes, the menu applies to all of them.
        """
        if self._drag is not None:
            return
        self.finish_text()
        i = self._hit_index(*self._units(event), interior=True)
        if i is None:
            return
        self.cancel_crop()
        if i not in self.selection:
            self._select((i,))
        n = len(self.selection)
        for item, start in ((0, len(self.drawing.shapes) - n), (1, 0)):  # disabled if already at the front / back
            there = sorted(self.selection) == list(range(start, start + n))
            self._shape_menu.entryconfigure(item, state="disabled" if there else "normal")
        try:
            self._shape_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._shape_menu.grab_release()

    def clear_all(self) -> None:
        self.finish_text()
        self._deselect()
        self.drawing.clear()
        self._update_tool_controls()
        self._changed()

    def undo(self) -> None:
        self.finish_text()
        self.cancel_crop()  # undo may change the picture: the pending box would mark another place
        self.drawing.undo()
        self._sync_page()
        self._deselect()
        self._update_tool_controls()
        self._changed()

    def redo(self) -> None:
        self.finish_text()
        self.cancel_crop()
        self.drawing.redo()
        self._sync_page()
        self._deselect()
        self._update_tool_controls()
        self._changed()

    def rotate_page(self) -> None:
        """Turns the A4 / A3 page and the drawing 90° clockwise (can be undone)."""
        self.finish_text()
        if not self.drawing.can_rotate:
            return
        self.drawing.rotate_page()
        self._deselect()
        self._sync_page()

    def _sync_page(self) -> None:
        """Updates the menu if a rotation (or its undo) changed the page; the trace also refreshes the screen."""
        if self.drawing.mode == "blank" and self.page_var.get() != self.drawing.preset:
            self.page_var.set(self.drawing.preset)

    def _on_page_change(self) -> None:
        self.finish_text()
        self.drawing.preset = self.page_var.get()
        self.canvas.yview_moveto(0)
        self._update_tool_controls()
        self._changed()

    def _changed(self) -> None:
        """The model changed: redraw the screen and tell the owner."""
        self.redraw()
        self.on_change()

    # --- mouse ----------------------------------------------------------------------------------------

    def _end_point(self, event, drag: dict) -> tuple[float, float]:
        """End of the drag; for lines and arrows, snapped to horizontal or vertical while Shift is held."""
        end = self._units(event)
        if drag["tool"] in ("line", "arrow") and event.state & SHIFT_MASK:
            return straightened(drag["start"], end)
        return end

    def _press(self, event) -> None:
        if self._text_editor is not None:
            self.finish_text()  # clicking elsewhere finishes the text (this click does nothing else)
            self._drag = None
            return
        tool = self.tool_var.get()
        x, y = self._units(event)
        grabbed = self._grab(event, x, y)
        had_selection = bool(self.selection)
        if not grabbed and had_selection:
            self._deselect()  # a drawing tool goes on drawing with this very press
            self.redraw()
        self._drag = {"tool": tool, "start": (x, y), "pixel": (event.x, event.y), "points": [(x, y)],
                      "no_dot": had_selection, **grabbed}
        if tool == "crop":
            self.cancel_crop()
        elif tool == "eraser":
            self._drag["erased"] = set()
            self._sweep((x, y), (x, y), self._drag["erased"])
            self._show_erase_marks()

    def _double_press(self, event) -> None:
        """Second press of two quick clicks: edits the text there; elsewhere it is an ordinary press."""
        if self.edit_text_at(event.x, event.y):
            return
        self._press(event)
        if self._drag is not None:
            self._drag["no_dot"] = True  # one dot is enough for a double click

    def _grab(self, event, x: float, y: float) -> dict:
        """What this press takes hold of: {"turn": index}, {"move": indexes, "hit": index} or {} (nothing).

        With the Select tool an unselected shape becomes selected; inside an unselected, unfilled box nothing is taken,
        so that shapes in it can be framed. With a drawing tool only the line (or the text) of a selected shape counts.
        """
        tool = self.tool_var.get()
        if tool != "select" and (tool not in MARK_TOOLS or not self.selection):
            return {}
        if self._on_handle(event):
            return {"turn": self.selected}
        if tool != "select":
            i = self._hit_index(x, y, text_only=tool == "text", filled=False)
            return {"move": self.selection, "hit": i} if i is not None and i in self.selection else {}
        i = self._hit_index(x, y)
        if i is None:
            i = self._hit_index(x, y, interior=True)
            if i not in self.selection:
                return {}
        elif i not in self.selection:
            self._select((i,))
        return {"move": self.selection, "hit": i}

    def _framed(self, a: tuple[float, float], b: tuple[float, float]) -> list[int]:
        """Indexes of the shapes that lie completely inside the frame with these corners."""
        (x0, x1), (y0, y1) = sorted((a[0], b[0])), sorted((a[1], b[1]))
        boxes = [self._bbox(shape) for shape in self.drawing.shapes]
        return [i for i, k in enumerate(boxes) if x0 <= k[0] and y0 <= k[1] and k[2] <= x1 and k[3] <= y1]

    def _away(self, event, d: dict) -> bool:
        """Whether the pointer is so far from the press that this is a drag, not a click."""
        px, py = d["pixel"]
        return abs(event.x - px) >= MIN_DRAG_PX or abs(event.y - py) >= MIN_DRAG_PX

    def _motion(self, event) -> None:
        d = self._drag
        if d is None:
            return
        if self._away(event, d):
            d["left_spot"] = True
        if "turn" in d or "move" in d:
            x, y = self._units(event)
            dx, dy = x - d["start"][0], y - d["start"][1]
            self._shape_preview = ({d["turn"]: self._turned(event, d)} if "turn" in d else
                                   {i: moved(self.drawing.shapes[i], dx, dy) for i in d["move"]})
            self._request_redraw()
            return
        if d["tool"] == "select":
            self.canvas.delete("preview")
            s, ox, oy, _, _ = self._view()
            corners = [c for x, y in (d["start"], self._units(event)) for c in (x * s + ox, y * s + oy)]
            self.canvas.create_rectangle(*corners, outline=SELECTION, dash=(4, 3), tags="preview")
            return
        if d["tool"] == "crop":
            self._draw_crop_overlay(self._crop_box(d["start"], self._units(event)), buttons=False)
            return
        if d["tool"] == "eraser":
            x, y = self._units(event)
            self._sweep(d["points"][-1], (x, y), d["erased"])
            d["points"].append((x, y))
            self._show_erase_marks()
            return
        if d["tool"] not in STROKE_TOOLS + ("highlighter",):
            return
        x, y = self._end_point(event, d)
        s, ox, oy, _, _ = self._view()

        def cv(px, py):
            return px * s + ox, py * s + oy

        self.canvas.delete("preview")
        hl = d["tool"] == "highlighter"
        color = self.hl_color if hl else self.pen_color
        width = max(1.0, self._pt_px(self.hl_width_var.get() if hl else self.pen_width_var.get()))
        dash = {"dashed": (6, 4), "dotted": (1, 3)}.get(self.dash_var.get(), ()) if not hl else ()
        if d["tool"] in ("pen", "highlighter"):
            d["points"].append((x, y))
            coords = [c for p in d["points"] for c in cv(*p)]
            if len(coords) >= 4:
                self.canvas.create_line(*coords, fill=color, width=width, capstyle=tk.ROUND, joinstyle=tk.ROUND,
                                        dash=dash, tags="preview")
            return
        box = (*cv(*d["start"]), *cv(x, y))
        if d["tool"] in ("line", "arrow"):
            self.canvas.create_line(*box, fill=color, width=width, dash=dash, tags="preview")
        elif d["tool"] == "rect":
            self.canvas.create_rectangle(*box, outline=color, fill=self.fill_color or "", width=width, dash=dash,
                                         tags="preview")
        else:
            self.canvas.create_oval(*box, outline=color, fill=self.fill_color or "", width=width, dash=dash,
                                    tags="preview")

    def _release(self, event) -> None:
        d, self._drag = self._drag, None
        self.canvas.delete("preview")
        self._shape_preview = {}
        if d is None:
            return
        tool = d["tool"]
        dragged = self._away(event, d)
        if "turn" in d or "move" in d or tool == "select":
            self._release_selection(event, d, dragged)
            return
        x, y = self._end_point(event, d)
        if tool == "eraser":
            self._sweep(d["points"][-1], (x, y), d["erased"])
            if d["erased"]:
                self.drawing.delete_many(d["erased"])
                self._deselect()
                self._changed()
            return
        if tool in MARK_TOOLS and not dragged and "left_spot" not in d:
            i = self._clicked_shape(tool, *d["start"])  # a click without dragging selects the shape under it
            if i is not None:
                self._select((i,))
                return
            if d["no_dot"] and tool != "text":
                return  # this click only ended the selection, or it is the second one of a double click
        if tool == "text":
            self._open_text_editor(x, y)
            return
        if tool == "crop":
            box = self._crop_box(d["start"], (x, y))
            if box[2] - box[0] >= 2 and box[3] - box[1] >= 2:
                self.pending_crop = box
                self._draw_crop_overlay(box, buttons=True)
            else:
                self.cancel_crop()
            return
        if tool not in STROKE_TOOLS + ("highlighter",):
            return
        if tool in ("pen", "highlighter"):
            pts = d["points"]
            if pts[-1] != (x, y):
                pts.append((x, y))
            if tool == "highlighter":
                shape = Pen(tuple(pts), self._hl_style(), highlighter=True)
            else:
                shape = Pen(tuple(pts), self._stroke_style())
        else:
            if not dragged:
                return
            (x0, y0) = d["start"]
            if tool in ("line", "arrow"):
                shape = Line((x0, y0), (x, y), self._stroke_style(), arrow=tool == "arrow")
            elif tool == "rect":
                shape = Rect(x0, y0, x, y, self._stroke_style(), self.fill_color)
            else:
                shape = Ellipse(x0, y0, x, y, self._stroke_style(), self.fill_color)
        self.drawing.add(shape)
        self._changed()

    def _release_selection(self, event, d: dict, dragged: bool) -> None:
        """End of turning, moving or framing shapes, or of a click with the Select tool."""
        x, y = self._units(event)
        if "turn" in d:
            new = self._turned(event, d)
            if new.angle != self.drawing.shapes[d["turn"]].angle:
                self.drawing.replace(d["turn"], new)
                self._sync_toolbar(new)
                self._changed()
            else:
                self.redraw()
        elif "move" in d and dragged:
            dx, dy = x - d["start"][0], y - d["start"][1]
            self.drawing.replace_many({i: moved(self.drawing.shapes[i], dx, dy) for i in d["move"]})
            self._changed()
        elif "move" in d:
            self._select((d["hit"],))  # a click on one of several selected shapes leaves only that one
        else:
            i = self._hit_index(*d["start"], interior=True)  # a click inside an unfilled box selects it
            self._select(self._framed(d["start"], (x, y)) if dragged else () if i is None else (i,))

    def _show_erase_marks(self) -> None:
        """Dashed red frame around the shapes touched by the eraser."""
        self.canvas.delete("preview")
        s, ox, oy, _, _ = self._view()
        for i in self._drag["erased"]:
            x0, y0, x1, y1 = self._bbox(self.drawing.shapes[i])
            self.canvas.create_rectangle(x0 * s + ox - 2, y0 * s + oy - 2, x1 * s + ox + 2, y1 * s + oy + 2,
                                         outline="#d62828", dash=(3, 3), tags="preview")

    # --- crop (only on a snip) ------------------------------------------------------------------------

    def _crop_box(self, a: tuple[float, float], b: tuple[float, float]) -> tuple[int, int, int, int]:
        """Normalized box from two corners, limited to the image (source pixels)."""
        w, h = self.drawing.background.size
        x0, x1 = sorted((round(a[0]), round(b[0])))
        y0, y1 = sorted((round(a[1]), round(b[1])))
        return max(0, x0), max(0, y0), min(w, x1), min(h, y1)

    def _draw_crop_overlay(self, box: tuple[int, int, int, int], buttons: bool) -> None:
        """Darkens the outside of the box; optionally adds the ✓ / ✗ buttons."""
        self.canvas.delete("crop")
        s, ox, oy, vw, vh = self._view()
        x0, y0, x1, y1 = (ox + box[0] * s, oy + box[1] * s, ox + box[2] * s, oy + box[3] * s)
        for r in ((ox, oy, ox + vw, y0), (ox, y1, ox + vw, oy + vh), (ox, y0, x0, y1), (x1, y0, ox + vw, y1)):
            if r[2] > r[0] and r[3] > r[1]:
                self.canvas.create_rectangle(*r, fill="black", stipple="gray50", width=0, tags="crop")
        self.canvas.create_rectangle(x0, y0, x1, y1, outline="#ffffff", dash=(4, 3), width=2, tags="crop")
        if buttons:
            bar = tk.Frame(self.canvas, background="#ffffff")
            ok = tk.Button(bar, text="✓", width=3, command=self.apply_crop, foreground="#2a9d3f")
            no = tk.Button(bar, text="✗", width=3, command=self.cancel_crop, foreground="#d62828")
            ok.pack(side="left")
            no.pack(side="left")
            Tooltip(ok, lambda: self._tip("crop.apply"))
            Tooltip(no, lambda: self._tip("crop.cancel"))
            self._crop_bar = bar
            self.canvas.create_window(min(x1, ox + vw, self.canvas.winfo_width()) - 2,
                                      min(y1, oy + vh, self.canvas.winfo_height()) - 2, anchor="se", window=bar,
                                      tags="crop")

    def apply_crop(self) -> None:
        """Enter / ✓: applies the pending crop (can be undone)."""
        box, self.pending_crop = self.pending_crop, None
        self._clear_crop_overlay()
        if box is None:
            return
        try:
            self.drawing.crop(*box)
        except ValueError:
            return
        self._deselect()
        self._update_tool_controls()
        self._changed()

    def _escape(self) -> None:
        """Esc: cancels a crop or a drag in progress; otherwise the window decides."""
        if self.pending_crop is not None or self._drag is not None or self.on_escape is None:
            self.cancel_crop()
        else:
            self.on_escape()

    def cancel_crop(self) -> None:
        """Esc / ✗: drops the pending crop."""
        self.pending_crop = None
        self._clear_crop_overlay()

    def _clear_crop_overlay(self) -> None:
        self.canvas.delete("crop")
        bar = getattr(self, "_crop_bar", None)
        if bar is not None:
            bar.destroy()
            self._crop_bar = None

    # --- text -----------------------------------------------------------------------------------------

    def _open_text_editor(self, x: float, y: float, initial: str = "", index: int | None = None) -> None:
        s, ox, oy, _, _ = self._view()
        size_px = max(6, round(self._pt_px(self.text_size_var.get())))
        frame = tk.Frame(self.canvas, background=SELECTION, padx=1, pady=1)
        editor = tk.Text(frame, width=24, height=2, font=(self.font_var.get(), -size_px), wrap="none",
                         borderwidth=0, undo=True, foreground=self.pen_color, insertbackground=self.pen_color,
                         background=_editor_background(self.pen_color))
        editor.pack()
        with use_language(self._lang):
            tk.Label(frame, text=t("text.hint"), background="#ffffe0", foreground="#404040",
                     font=("Segoe UI", 8)).pack(fill="x")
        editor.insert("1.0", initial)
        left, top = x, y
        if index is not None:  # for a turned text the box opens at the text's top left corner on screen
            left, top, _, _ = self._bbox(self.drawing.shapes[index])
        self._text_window = self.canvas.create_window(left * s + ox, top * s + oy, anchor="nw", window=frame)
        self._text_frame = frame
        self._text_editor, self._text_pos, self._editing_index = editor, (x, y), index
        editor.bind("<Return>", lambda e: (self.finish_text(), "break")[1])
        editor.bind("<Shift-Return>", lambda e: (editor.insert("insert", "\n"), "break")[1])
        editor.bind("<Escape>", lambda e: (self.cancel_text(), "break")[1])
        editor.focus_set()

    def _close_text_editor(self) -> tuple[str, tuple[float, float], int | None]:
        editor = self._text_editor
        text = editor.get("1.0", "end-1c")
        result = (text, self._text_pos, self._editing_index)
        self.canvas.delete(self._text_window)
        self._text_frame.destroy()
        self._text_editor = self._text_window = self._text_pos = self._editing_index = None
        return result

    def finish_text(self) -> None:
        """Closes the open text box; adds the text or updates the edited one (deletes it if empty)."""
        if self._text_editor is None:
            return
        text, (x, y), index = self._close_text_editor()
        if index is None:
            if text.strip():
                self.drawing.add(Text(x, y, text, float(self.text_size_var.get()), self.pen_color,
                                      self.font_var.get(), self.angle_var.get()))
        else:
            old = self.drawing.shapes[index]
            if not text.strip():
                self.drawing.delete(index)
                self._deselect()
            elif text != old.text:
                self.drawing.replace(index, replace(old, text=text))
        self._changed()

    def cancel_text(self) -> None:
        """Esc: closes the text box without adding or changing anything."""
        if self._text_editor is not None:
            self._close_text_editor()
            self.redraw()

    def edit_text_at(self, x: int, y: int) -> bool:
        """Opens the text box to edit the text at the canvas point (double-click); False if there is no text."""
        self.finish_text()
        s, ox, oy, _, _ = self._view()
        i = self._hit_index((self.canvas.canvasx(x) - ox) / s, (self.canvas.canvasy(y) - oy) / s, text_only=True)
        if i is None:
            return False
        shape = self.drawing.shapes[i]
        self._select((i,))
        self._open_text_editor(shape.x, shape.y, initial=shape.text, index=i)
        return True

    # --- drawing --------------------------------------------------------------------------------------

    def _draw_selection(self, shape) -> None:
        """Selection frame; for a text the frame turns with it and a round turning handle is added."""
        s, ox, oy, _, _ = self._view()
        if not isinstance(shape, Text):
            x0, y0, x1, y1 = self._bbox(shape)
            self.canvas.create_rectangle(x0 * s + ox - 3, y0 * s + oy - 3, x1 * s + ox + 3, y1 * s + oy + 3,
                                         outline=SELECTION, dash=(4, 3), tags="sel")
            return
        corners = text_corners(shape, *self._text_size(shape), pad=3 / s)
        self.canvas.create_polygon(*[c for x, y in corners for c in (x * s + ox, y * s + oy)], fill="",
                                   outline=SELECTION, dash=(4, 3), tags="sel")
        if (self.selected is not None and self._text_editor is None
                and self.tool_var.get() in ("select",) + MARK_TOOLS):
            base, (x, y) = self._handle(shape)
            self.canvas.create_line(*base, x, y, fill=SELECTION, tags="sel")
            self.canvas.create_oval(x - HANDLE_R_PX, y - HANDLE_R_PX, x + HANDLE_R_PX, y + HANDLE_R_PX,
                                    fill="#ffffff", outline=SELECTION, width=2, tags="sel")

    def _request_redraw(self) -> None:
        """While dragging: a single redraw when idle for a series of movements."""
        if self._idle_job is None:
            self._idle_job = self.after_idle(self._run_idle_redraw)

    def _run_idle_redraw(self) -> None:
        self._idle_job = None
        self.redraw()

    def _schedule_redraw(self) -> None:
        if self._redraw_job is not None:
            self.after_cancel(self._redraw_job)
        self._redraw_job = self.after(REDRAW_DELAY_MS, self._run_scheduled_redraw)

    def _run_scheduled_redraw(self) -> None:
        self._redraw_job = None
        self.redraw()

    @in_own_language
    def redraw(self) -> None:
        """Redraws the screen from the model with cairo; adds the selection frame with Tk."""
        if not self.winfo_exists():
            return
        s, ox, oy, vw, vh = self._view()
        shown = self.drawing
        if self._shape_preview:  # the dragged shapes are shown at their new place without entering the history
            shown = copy.copy(self.drawing)
            shown.shapes = tuple(self._shape_preview.get(i, shape) for i, shape in enumerate(self.drawing.shapes))
        px, py, pw, ph, origin = ox, oy, vw, vh, (0.0, 0.0)
        bounded = self._bounds() is not None
        if bounded:  # only the part visible on the canvas is drawn (memory at large zoom)
            x0, y0 = max(0, ox), max(0, oy)
            x1 = min(max(1, self.canvas.winfo_width()), ox + vw)
            y1 = min(max(1, self.canvas.winfo_height()), oy + vh)
            px, py, pw, ph = x0, y0, max(1, x1 - x0), max(1, y1 - y0)
            origin = ((x0 - ox) / s, (y0 - oy) / s)
        self._photo = ImageTk.PhotoImage(render_view(shown, s, (pw, ph), origin, outside=rgb("outside")))
        self._show_zoom()
        self.canvas.delete("view", "sel")
        self.canvas.create_image(px, py, anchor="nw", image=self._photo, tags="view")
        self.canvas.tag_lower("view")
        if self.drawing.mode == "blank":
            # A4 / A3: the page is placed inside the canvas (_view), the scroll bar is not used
            self.canvas.configure(scrollregion=(0, 0, 1, 1) if bounded else (0, 0, vw, vh))
        for i in self.selection:
            if i < len(shown.shapes):
                self._draw_selection(shown.shapes[i])
        if self._text_window is not None:
            self.canvas.tag_raise(self._text_window)
        if self.pending_crop is not None:  # the darkening is placed again when the window size changes
            self._clear_crop_overlay()
            self._draw_crop_overlay(self.pending_crop, buttons=True)
