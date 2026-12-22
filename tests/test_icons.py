import pytest
from PIL import Image, ImageChops

import snip_icons
from snip_icons import ICON_NAMES, LOGO_ICO_SIZES, Tooltip, dash_sample, make_icon, make_logo, save_logo_files, swatch


@pytest.mark.parametrize("name", ICON_NAMES)
def test_every_icon_draws_something(name):
    img = make_icon(name, 24)
    assert img.size == (24, 24) and img.mode == "RGBA"
    assert img.getbbox() is not None  # not empty


def test_icons_differ():
    assert make_icon("pen", 24).tobytes() != make_icon("highlighter", 24).tobytes()


def test_unknown_icon_raises():
    with pytest.raises(KeyError):
        make_icon("missing", 24)


def test_swatch_color():
    assert swatch("#d62828", 16).convert("RGB").getpixel((8, 8)) == (214, 40, 40)


def test_dash_samples_differ():
    assert dash_sample("solid", 40, 10).tobytes() != dash_sample("dotted", 40, 10).tobytes()


def test_tooltip_show_hide(root):
    import tkinter as tk

    b = tk.Button(root, text="x")
    b.pack()
    tip = Tooltip(b, lambda: "Pen (P)")
    tip.show()
    root.update()
    assert tip.window is not None and tip.label.cget("text") == "Pen (P)"
    tip.hide()
    assert tip.window is None


@pytest.mark.parametrize("size", [16, 24, 32, 48, 256])
def test_logo_is_square_rgba_and_not_empty(size):
    img = make_logo(size)
    assert img.size == (size, size) and img.mode == "RGBA" and img.getbbox() is not None


def test_logo_files_keep_each_size_drawn_for_that_size(tmp_path):
    png, ico = save_logo_files(tmp_path)
    assert Image.open(png).size == (512, 512)
    icon = Image.open(ico)
    assert set(icon.info["sizes"]) == {(s, s) for s in LOGO_ICO_SIZES}
    for s in (16, 32, 48):  # small sizes are the simplified form, not the large logo reduced
        icon.size = (s, s)
        icon.load()
        assert ImageChops.difference(icon.convert("RGBA"), make_logo(s)).getbbox() is None


def test_logo_draws_without_arial(monkeypatch):
    monkeypatch.setattr(snip_icons, "LOGO_FONT", "no_such_font.ttf")
    assert make_logo(64).getbbox() is not None


def test_no_fill_swatch_is_white_with_a_red_slash():
    img = swatch(None, 16).convert("RGB")
    assert img.getpixel((3, 3)) == (255, 255, 255) and img.getpixel((8, 7)) == (214, 40, 40)
