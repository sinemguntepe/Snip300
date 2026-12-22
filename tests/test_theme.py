"""Look: dark and light theme, colors, Mica only on the main window, dark title bars."""

import sys

import pytest

import snip_theme


@pytest.fixture
def dark(root, monkeypatch):
    monkeypatch.setattr(snip_theme, "_dark", False)  # so that the theme state does not leak between tests
    if not snip_theme.set_theme(root, "dark"):
        pytest.skip("sv-ttk is not installed")
    return root


def test_light_colors_without_theme(monkeypatch):
    monkeypatch.setattr(snip_theme, "_dark", False)
    assert snip_theme.color("warn") == "#b35900"
    assert snip_theme.rgb("outside") == (230, 230, 230)


def test_dark_theme_switches_ttk_and_colors(dark):
    from tkinter import ttk

    assert "dark" in ttk.Style(dark).theme_use()
    assert snip_theme.is_dark()
    assert snip_theme.color("icon") == "#e6e6e6"
    assert snip_theme.rgb("outside") == (43, 43, 43)


def test_mica_and_title_bar_do_nothing_in_light_theme(root, monkeypatch):
    monkeypatch.setattr(snip_theme, "_dark", False)
    assert snip_theme.apply_mica(root) is False
    assert snip_theme.dark_title_bar(root) is False


@pytest.mark.skipif(sys.platform != "win32" or sys.getwindowsversion().build < snip_theme.MICA_MIN_BUILD,
                    reason="Mica needs Windows 11 22H2+")
def test_mica_on_windows_11(dark):
    from tkinter import ttk

    assert snip_theme.apply_mica(dark) is True
    assert ttk.Style(dark).lookup("Mica.TFrame", "background") == snip_theme.MICA_KEY
    assert snip_theme.dark_title_bar(dark) is True


def test_dark_icons_are_light(dark):
    from snip_icons import make_icon

    img = make_icon("pen", 24, snip_theme.color("icon"))
    opaque = [px[:3] for px in img.convert("RGBA").get_flattened_data() if px[3] == 255]
    assert opaque and min(min(c) for c in opaque) > 200  # light color on a dark button


def test_toolbutton_uses_fast_background_and_shows_selection(dark):
    from tkinter import ttk

    style = ttk.Style(dark)
    assert "Bar.Toolbutton.button" in str(style.layout("Toolbutton"))
    assert style.lookup("Toolbutton", "padding") in ("3", 3, (3,), ("3",))


def _luminance(widget, option):
    return sum(widget.winfo_rgb(widget.cget(option))) / 3 / 65535


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_menus_and_line_samples_are_readable(dark, mode):
    """The check mark and the line samples are visible against the menu background."""
    import tkinter as tk

    from snip_drawing import Drawing
    from snip_markup import MarkupPanel

    top = tk.Toplevel(dark)
    top.withdraw()
    panel = MarkupPanel(top, Drawing("blank"))
    for m in ("light", mode):  # the theme at the start and after switching
        assert snip_theme.set_theme(dark, m)
        dark.update()
    assert panel.canvas.cget("background") == snip_theme.color("outside")
    for menu in panel._menus:
        background = _luminance(menu, "background")
        assert abs(_luminance(menu, "selectcolor") - background) > 0.5
        assert abs(_luminance(menu, "foreground") - background) > 0.5
    photo = panel._images["dashsolid"]
    r, g, b = dark.tk.call(str(photo), "get", photo.width() // 2, photo.height() // 2)[:3]
    assert abs((r + g + b) / 3 / 255 - background) > 0.5


def test_mode_is_remembered(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert snip_theme.load_mode() == "dark"
    snip_theme.save_mode("light")
    assert snip_theme.load_mode() == "light"
    snip_theme.settings_path().write_text("{", encoding="utf-8")
    assert snip_theme.load_mode() == "dark"


def test_switching_back_and_forth(dark):
    from tkinter import ttk

    for mode in ("light", "dark", "light"):
        assert snip_theme.set_theme(dark, mode)
        assert snip_theme.is_dark() is (mode == "dark")
        assert mode in ttk.Style(dark).theme_use()
        assert "Bar.Toolbutton.button" in str(ttk.Style(dark).layout("Toolbutton"))


def test_unreadable_theme_files_do_not_stop_the_program(root, monkeypatch):
    import tkinter as tk

    sv_ttk = pytest.importorskip("sv_ttk")

    def fail(*args):
        raise tk.TclError("couldn't read file")

    monkeypatch.setattr(sv_ttk, "set_theme", fail)
    assert snip_theme.set_theme(root, "dark") is False
