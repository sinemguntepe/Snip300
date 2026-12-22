"""Snip300 look: Sun Valley dark and light theme, Windows 11 Mica background on the main window in dark mode.

Sources:
- sv-ttk (Sun Valley ttk theme, rdbende): https://github.com/rdbende/Sun-Valley-ttk-theme — `sv_ttk.set_theme("dark" | "light", root)`.
- Microsoft Learn, DWMWINDOWATTRIBUTE: DWMWA_USE_IMMERSIVE_DARK_MODE = 20,
  DWMWA_SYSTEMBACKDROP_TYPE = 38 (Windows 11 22H2, build 22621 and later);
  DWM_SYSTEMBACKDROP_TYPE: DWMSBT_NONE = 1, DWMSBT_MAINWINDOW = 2 (Mica).
- Microsoft Learn, DwmExtendFrameIntoClientArea: margins of -1 → the background covers the whole window.

Why Mica is only on the main window: colors drawn by Tk are added to the Mica background (black = transparent).
In the preview and drawing windows this would distort the colors of the snip and the drawing on screen; those
windows have a dark but solid background. Saved files are not affected by the theme.
No Mica in light mode: for the same reason dark text would become transparent and unreadable.

If sv-ttk is not installed or the Windows version does not support it, the program runs with the standard look.
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_NONE = 1
DWMSBT_MAINWINDOW = 2  # Mica
MICA_MIN_BUILD = 22621  # DWMWA_SYSTEMBACKDROP_TYPE exists from this build on
DARK_TITLE_MIN_BUILD = 19041  # attribute 20 from this build on (before it, the undocumented 19)
MICA_KEY = "#000000"  # background color where Mica shows through (black pixels are transparent)
MODES = ("dark", "light")  # the first one is the default

# (light theme, dark theme)
_COLORS: dict[str, tuple[str, str]] = {
    "hint": ("#555555", "#c8c8c8"),
    "warn": ("#b35900", "#ffb454"),
    "icon": ("#202020", "#e6e6e6"),
    "outside": ("#e6e6e6", "#2b2b2b"),  # outside the page / picture on the canvas
}

_dark = False


def is_dark() -> bool:
    return _dark


def color(name: str) -> str:
    """Color in the current theme (e.g. color("warn"))."""
    return _COLORS[name][1 if _dark else 0]


def rgb(name: str) -> tuple[int, int, int]:
    c = color(name)
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def settings_path() -> Path:
    """File that stores the chosen mode (in the user's folder, outside the program folder)."""
    base = os.environ.get("APPDATA") or Path.home() / ".config"
    return Path(base) / "Snip300" / "settings.json"


def load_mode() -> str:
    """Last chosen mode; dark if the file is missing or broken."""
    try:
        mode = json.loads(settings_path().read_text(encoding="utf-8"))["theme"]
    except (OSError, ValueError, KeyError, TypeError):
        return MODES[0]
    return mode if mode in MODES else MODES[0]


def save_mode(mode: str) -> None:
    """Stores the mode for the next start; the program is not affected if it cannot be written."""
    try:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"theme": mode}), encoding="utf-8")
    except OSError:
        pass


def style_menu(menu: tk.Menu) -> None:
    """Makes the check mark in a drop-down menu readable.

    tk_setPalette, called by sv-ttk, leaves this color black in the dark theme and white in the light one (same as
    the background).
    """
    menu.configure(selectcolor=color("icon"))


def _repaint(widget: tk.Misc) -> None:
    """Tells the new mode to every window and part that has an `apply_theme` method."""
    for child in widget.winfo_children():
        if hasattr(child, "apply_theme"):
            child.apply_theme()
        else:
            _repaint(child)


def set_theme(root: tk.Tk, mode: str) -> bool:
    """Turns on the Sun Valley dark or light theme; False without sv-ttk (standard look).

    Open windows take the new colors in `apply_theme` when the theme event arrives.
    """
    global _dark
    if mode not in MODES:
        raise ValueError(f"Unknown theme: {mode!r}")
    try:
        import sv_ttk
        sv_ttk.set_theme(mode, root)
    except (ImportError, tk.TclError):  # not installed or files unreadable: the program must still open
        return False
    # The icon buttons in the toolbar are tight: sv-ttk's side padding of 8 px makes the drawing window very wide.
    style = ttk.Style(root)
    style.configure("Bar.TButton", padding=3)
    style.configure("Toolbutton", padding=3)
    _fast_toolbutton(root, style, mode)
    if not getattr(root, "_snip300_theme_hook", False):
        # On <<ThemeChanged>> sv-ttk paints all tk parts (menus, canvas) in its own color with tk_setPalette.
        # This binding runs right after it in the same event and gives the windows their own colors back.
        root.bind_class(root.winfo_class(), "<<ThemeChanged>>", lambda e: _repaint(root), add="+")
        root._snip300_theme_hook = True
    _dark = mode == "dark"
    return True


_keep: list[tk.PhotoImage] = []  # Tk images are deleted when Python keeps no reference


def _fast_toolbutton(root: tk.Tk, style: ttk.Style, mode: str) -> None:
    """Makes the background of sv-ttk's tool buttons fast and the selected tool visible.

    sv-ttk tiles the "Toolbutton" background from a transparent 10 × 10 px image (border 4 px): the 2 × 2 px in the
    middle are drawn hundreds of times per button, which is slow. Here the same element is rebuilt with a transparent
    64 × 64 px background (a single tile). sv-ttk has no look for a selected tool; it gets the normal button
    background ("button-rest"). ttk elements belong to a theme: they are created once per theme.
    """
    if "Bar.Toolbutton.button" in style.element_names():
        return

    def sprite(name: str) -> str:
        return root.tk.eval(f"set ::ttk::theme::sv_{mode}::I({name})")

    blank = tk.PhotoImage(master=root, width=64, height=64)  # an empty PhotoImage is transparent
    _keep.append(blank)
    style.element_create("Bar.Toolbutton.button", "image", blank,
                         ("disabled", sprite("button-dis")), ("pressed", sprite("button-pressed")),
                         ("active focus", sprite("button-focus-hover")), ("active", sprite("button-hover")),
                         ("selected", sprite("button-rest")), ("focus", sprite("button-focus")),
                         border=4, sticky="nsew", width=10, height=10)  # smallest size 10 px, as in sv-ttk
    style.layout("Toolbutton", [("Bar.Toolbutton.button", {"sticky": "nswe", "children": [
        ("Toolbutton.padding", {"sticky": "nswe", "children": [("Toolbutton.label", {"side": "left", "expand": 1})]})]})])


def _windows_build() -> int:
    return sys.getwindowsversion().build if sys.platform == "win32" else 0


def _hwnd(window: tk.Misc) -> int:
    window.update_idletasks()
    return int(window.wm_frame(), 16)


def _dwm_set(hwnd: int, attribute: int, value: int) -> bool:
    v = ctypes.c_int(value)
    return ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(v), ctypes.sizeof(v)) == 0


class _Margins(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


def dark_title_bar(window: tk.Misc) -> bool:
    """Matches the title bar to the mode; True if the bar is dark."""
    if _windows_build() < DARK_TITLE_MIN_BUILD:
        return False
    return _dwm_set(_hwnd(window), DWMWA_USE_IMMERSIVE_DARK_MODE, int(_dark)) and _dark


def apply_mica(window: tk.Tk | tk.Toplevel) -> bool:
    """Gives the window the Mica background; it shows behind parts styled "Mica.TFrame" / "Mica.TLabel".

    Only in the dark theme and on Windows 11 22H2+; otherwise changes nothing and returns False.
    """
    if not _dark or _windows_build() < MICA_MIN_BUILD:
        return False
    hwnd = _hwnd(window)
    if not (_dwm_set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1)
            and _dwm_set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_MAINWINDOW)):
        return False
    margins = _Margins(-1, -1, -1, -1)
    if ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins)) != 0:
        return False
    style = ttk.Style(window)
    style.configure("Mica.TFrame", background=MICA_KEY)
    style.configure("Mica.TLabel", background=MICA_KEY)
    window.configure(background=MICA_KEY)
    return True


def remove_mica(window: tk.Tk | tk.Toplevel) -> None:
    """When switching to light mode: removes the Mica background and gives the window the theme's solid one.

    The "Mica." styles are defined only in the dark theme; in the light theme they look normal by themselves.
    """
    window.configure(background=ttk.Style(window).lookup("TFrame", "background"))
    if _windows_build() >= MICA_MIN_BUILD:
        hwnd = _hwnd(window)
        _dwm_set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_NONE)
        margins = _Margins(0, 0, 0, 0)
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
