import tkinter as tk

import pytest
from PIL import Image

from snip_drawing import Drawing
from snip_markup import HL_WIDTHS_PT, MarkupPanel, icon_scale
from tests.gui_helpers import _shown, click, drag, key


def make(root, drawing, w=900, h=600):
    top = tk.Toplevel(root)
    panel = MarkupPanel(top, drawing)
    panel.pack(fill="both", expand=True)
    top.geometry(f"{w}x{h}")
    _shown(panel)
    panel.update()
    return panel


def test_image_starts_with_select_and_red(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white")))
    assert p.tool_var.get() == "select" and p.pen_color == "#d62828"


def test_blank_starts_with_pen_and_black(root):
    p = make(root, Drawing("blank"))
    assert p.tool_var.get() == "pen" and p.pen_color == "#000000"


def test_view_scale_follows_window_size(root):
    # An image large enough not to reach the limit of 2 times enlargement
    p = make(root, Drawing("image", Image.new("RGB", (1600, 1200), "white")), 900, 700)
    small = p.view_scale
    p.winfo_toplevel().geometry("1400x1000")
    p.update()
    assert p.view_scale > small


def test_image_zoom_capped_at_2x(root):
    p = make(root, Drawing("image", Image.new("RGB", (50, 40), "white")), 1200, 900)
    assert p.view_scale == pytest.approx(2.0)


def test_rect_uses_pen_style_with_dash(root):
    p = make(root, Drawing("blank"))
    p.dash_var.set("dotted")
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    assert p.drawing.shapes[0].style.dash == "dotted"


def test_highlighter_has_its_own_color_and_width(root):
    p = make(root, Drawing("blank"))
    p.set_color("#d62828")
    p.set_tool("highlighter")
    assert p.hl_color == "#ffd60a" and p.hl_width_var.get() == 8.0
    drag(p, (100, 100), (400, 100))
    s = p.drawing.shapes[0]
    assert s.highlighter and s.style.color == "#ffd60a" and s.style.width_pt == 8.0
    p.set_tool("pen")
    assert p.pen_color == "#d62828"


def test_palette_sets_color(root):
    p = make(root, Drawing("blank"))
    p.set_color("#2a9d3f")
    assert p.pen_color == "#2a9d3f"


def test_panel_survives_tiny_size(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white")), 200, 150)
    p.redraw()
    assert p.view_scale > 0


def test_on_change_called_after_drawing(root):
    calls = []
    top = tk.Toplevel(root)
    p = MarkupPanel(top, Drawing("blank"), on_change=lambda: calls.append(1))
    p.pack(fill="both", expand=True)
    top.geometry("900x600")
    _shown(p)
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    assert calls


def test_select_and_move(root):
    p = make(root, Drawing("blank"))
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    before = p.drawing.shapes[0]
    p.set_tool("select")
    drag(p, (100, 100), (150, 120))  # grab the left edge
    s = p.view_scale
    r = p.drawing.shapes[0]
    assert (r.x0, r.y0) == pytest.approx((before.x0 + 50 / s, before.y0 + 20 / s))


def test_delete_key_undo_redo(root):
    p = make(root, Drawing("blank"))
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    p.set_tool("select")
    click(p, 100, 100)
    assert p.selected == 0
    top = p.winfo_toplevel()
    key(top, "<Delete>")
    assert p.drawing.shapes == ()
    key(top, "<Control-z>")
    assert len(p.drawing.shapes) == 1
    key(top, "<Control-y>")
    assert p.drawing.shapes == ()


def test_style_change_applies_to_selected(root):
    p = make(root, Drawing("blank"))
    p.set_tool("line")
    drag(p, (100, 100), (500, 100))
    p.set_tool("select")
    click(p, 300, 100)
    p.pen_width_var.set(3.0)
    p.update()
    assert p.drawing.shapes[0].style.width_pt == 3.0
    p.undo()
    assert p.drawing.shapes[0].style.width_pt == 1.0


def test_double_click_edits_text(root):
    p = make(root, Drawing("blank"))
    p.set_tool("text")
    click(p, 50, 40)
    p._text_editor.insert("1.0", "abc")
    p.finish_text()
    p.set_tool("select")
    p.edit_text_at(55, 45)  # Tk does not allow a double-click through event_generate
    p.update()
    p._text_editor.delete("1.0", "end")
    p._text_editor.insert("1.0", "xyz")
    p.finish_text()
    assert p.drawing.shapes[0].text == "xyz"


def test_eraser_drag_deletes_touched_in_one_step(root):
    p = make(root, Drawing("blank"))
    p.set_tool("line")
    for y in (100, 200, 300):
        drag(p, (100, y), (300, y))
    p.set_tool("eraser")
    drag(p, (200, 80), (200, 220))  # crosses the first two lines
    assert len(p.drawing.shapes) == 1
    p.undo()
    assert len(p.drawing.shapes) == 3


def test_clear_all_and_undo(root):
    p = make(root, Drawing("blank"))
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    p.clear_all()
    assert p.drawing.shapes == ()
    p.undo()
    assert len(p.drawing.shapes) == 1


def test_enter_finishes_shift_enter_newline_escape_cancels(root):
    p = make(root, Drawing("blank"))
    p.set_tool("text")
    click(p, 50, 40)
    ed = p._text_editor
    ed.insert("1.0", "a")
    key(ed, "<Shift-Return>")
    ed.insert("end", "b")
    key(ed, "<Return>")
    assert p.drawing.shapes[0].text == "a\nb"
    click(p, 300, 200)  # new text box
    p._text_editor.insert("1.0", "cancel")
    key(p._text_editor, "<Escape>")
    assert len(p.drawing.shapes) == 1 and p._text_editor is None


def test_text_uses_selected_font(root):
    p = make(root, Drawing("blank"))
    p.font_var.set("Times New Roman")
    p.set_tool("text")
    click(p, 50, 40)
    p._text_editor.insert("1.0", "x")
    p.finish_text()
    assert p.drawing.shapes[0].font == "Times New Roman"


def test_shortcuts_ignored_while_typing(root):
    p = make(root, Drawing("blank"))
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    p.set_tool("text")
    click(p, 500, 300)
    top = p.winfo_toplevel()
    key(top, "<Control-z>")
    key(top, "<Delete>")
    assert len(p.drawing.shapes) == 1


def test_move_drag_coalesces_redraws(root, monkeypatch):
    p = make(root, Drawing("blank"))
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    p.set_tool("select")
    calls = []
    orig = p.redraw
    monkeypatch.setattr(p, "redraw", lambda: calls.append(1) or orig())
    c = p.canvas
    c.event_generate("<ButtonPress-1>", x=100, y=100)
    after_press = len(calls)
    for x in range(110, 200, 10):
        c.event_generate("<B1-Motion>", x=x, y=100)
    assert len(calls) == after_press  # the movements have not redrawn yet
    p.update()
    assert len(calls) == after_press + 1  # a single redraw when idle


def test_eraser_sweep_computes_view_once(root, monkeypatch):
    p = make(root, Drawing("blank"))
    p.set_tool("line")
    for y in (100, 200, 300):
        drag(p, (100, y), (300, y))
    calls = []
    orig = p._view
    monkeypatch.setattr(p, "_view", lambda: calls.append(1) or orig())
    p._sweep((0, 0), (80, 80), set())
    assert len(calls) == 1


def test_click_with_jitter_does_not_move(root):
    p = make(root, Drawing("blank"))
    p.set_tool("rect")
    drag(p, (100, 50), (300, 150))
    p.set_tool("select")
    before = p.drawing.shapes
    drag(p, (100, 100), (101, 100))  # 1 px of jitter
    assert p.drawing.shapes == before


def test_highlighter_widths_include_2pt():
    assert HL_WIDTHS_PT == (2.0, 4.0, 8.0, 12.0)


@pytest.mark.parametrize("w, s", [(600, 1.0), (900, 1.0), (1250, 1.175), (1600, 1.35), (2400, 1.35)])
def test_icon_scale(w, s):
    assert icon_scale(w) == pytest.approx(s)


def test_icons_grow_with_window(root):
    p = make(root, Drawing("blank"), 800, 600)
    small = p.icon_px
    p.winfo_toplevel().geometry("1700x900")
    p.update()
    p.after(200)
    p.update()
    assert p.icon_px > small


def test_crop_tool_drag_and_enter(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white"), "original"), 900, 700)
    p.set_tool("crop")
    s, ox, oy, _, _ = p._view()
    drag(p, (ox + 50 * s, oy + 40 * s), (ox + 350 * s, oy + 260 * s))
    assert p.pending_crop is not None
    key(p.winfo_toplevel(), "<Return>")
    w, h = p.drawing.background.size
    assert abs(w - 300) <= 2 and abs(h - 220) <= 2
    p.undo()
    assert p.drawing.background.size == (400, 300)


def test_crop_escape_cancels(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white"), "original"), 900, 700)
    p.set_tool("crop")
    s, ox, oy, _, _ = p._view()
    drag(p, (ox + 50 * s, oy + 40 * s), (ox + 350 * s, oy + 260 * s))
    key(p.winfo_toplevel(), "<Escape>")
    assert p.pending_crop is None and p.drawing.background.size == (400, 300)


def test_crop_rectangle_is_clamped_to_image(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white"), "original"), 900, 700)
    p.set_tool("crop")
    s, ox, oy, vw, vh = p._view()
    drag(p, (ox + 100 * s, oy + 100 * s), (ox + vw + 50, oy + vh + 50))
    x0, y0, x1, y1 = p.pending_crop
    assert (x1, y1) == (400, 300)


def test_enter_in_text_box_does_not_crop(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white"), "original"), 900, 700)
    p.set_tool("crop")
    s, ox, oy, _, _ = p._view()
    drag(p, (ox + 50 * s, oy + 40 * s), (ox + 350 * s, oy + 260 * s))
    p.set_tool("text")
    click(p, ox + 100 * s, oy + 100 * s)
    key(p._text_editor, "<Return>")
    assert p.drawing.background.size == (400, 300)


def test_no_crop_button_on_blank_page(root):
    p = make(root, Drawing("blank"))
    assert "crop" not in p.tool_buttons


def _drag_box(p, a, b):
    """Drags from a to b in source pixels (the view is measured again each time)."""
    s, ox, oy, _, _ = p._view()
    drag(p, (ox + a[0] * s, oy + a[1] * s), (ox + b[0] * s, oy + b[1] * s))


def test_undo_and_redo_drop_a_pending_crop(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white"), "original"), 900, 700)
    p.set_tool("crop")
    _drag_box(p, (50, 40), (350, 260))
    key(p.winfo_toplevel(), "<Return>")
    _drag_box(p, (10, 10), (100, 100))
    assert p.pending_crop is not None
    p.undo()  # the image is 400 × 300 again: the old box would mark another place
    assert p.pending_crop is None
    _drag_box(p, (10, 10), (100, 100))
    p.redo()
    assert p.pending_crop is None


def test_set_drawing_drops_a_pending_crop(root):
    p = make(root, Drawing("image", Image.new("RGB", (400, 300), "white"), "original"), 900, 700)
    p.set_tool("crop")
    _drag_box(p, (50, 40), (350, 260))
    p.set_drawing(Drawing("image", Image.new("RGB", (200, 100), "white"), "original"))
    assert p.pending_crop is None


# --- zoom in the snip preview ------------------------------------------------------------------------


def _snip(root):
    img = Image.new("RGB", (400, 300), "white")
    img.paste((0, 0, 0), (200, 150, 210, 160))  # black square: pixels (200,150)-(210,160) of the snip
    return make(root, Drawing("image", img), 900, 600)


def _wheel(p, x, y, up=True):
    p.canvas.event_generate("<MouseWheel>", x=x, y=y, delta=120 if up else -120)
    p.update()


def test_wheel_zooms_in_and_out_around_cursor(root):
    from snip_markup import ZOOM_STEP

    p = _snip(root)
    fit = p.view_scale
    s, ox, oy, _, _ = p._view()
    cx, cy = ox + 205 * s, oy + 155 * s  # center of the black square, canvas pixels
    _wheel(p, cx, cy)
    s2, ox2, oy2, _, _ = p._view()
    assert s2 == pytest.approx(fit * ZOOM_STEP)
    # the snip point under the pointer stays in place
    assert ((cx - ox2) / s2, (cy - oy2) / s2) == pytest.approx((205, 155), abs=1)
    _wheel(p, cx, cy, up=False)
    assert p.view_scale == pytest.approx(fit)


def test_ctrl_e_fits_again(root):
    p = _snip(root)
    fit = p.view_scale
    for _ in range(5):
        _wheel(p, 300, 300)
    assert p.view_scale > fit
    key(p.winfo_toplevel(), "<Control-e>")
    assert p.view_scale == pytest.approx(fit)


def test_zoom_has_limits(root):
    from snip_markup import MAX_VIEW_ZOOM, MIN_ZOOM_OF_FIT

    p = _snip(root)
    fit = p.view_scale
    for _ in range(40):
        _wheel(p, 300, 300)
    assert p.view_scale == pytest.approx(MAX_VIEW_ZOOM)
    for _ in range(60):
        _wheel(p, 300, 300, up=False)
    assert p.view_scale == pytest.approx(fit * MIN_ZOOM_OF_FIT)


def test_deep_zoom_shows_true_pixels_and_keeps_drawing_in_place(root):
    p = _snip(root)
    s, ox, oy, _, _ = p._view()
    cx, cy = ox + 205 * s, oy + 155 * s
    for _ in range(20):
        _wheel(p, cx, cy)
    p.update()
    # the picture on screen shows the inside of the black square under the pointer
    photo = p._photo
    x0, y0 = p.canvas.coords("view")
    from PIL import ImageTk

    assert ImageTk.getimage(photo).getpixel((int(cx - x0), int(cy - y0)))[:3] == (0, 0, 0)
    # a rectangle drawn while zoomed in lands at the right place in snip pixels
    p.set_tool("rect")
    drag(p, (cx - 20, cy - 20), (cx + 20, cy + 20))
    r = p.drawing.shapes[-1]
    assert 200 <= min(r.x0, r.x1) < 205 < max(r.x0, r.x1) <= 210


def test_middle_drag_pans_when_zoomed(root):
    p = _snip(root)
    for _ in range(8):
        _wheel(p, 450, 300)
    _, ox, oy, _, _ = p._view()
    c = p.canvas
    c.event_generate("<ButtonPress-2>", x=400, y=300)
    c.event_generate("<B2-Motion>", x=350, y=280)
    c.event_generate("<ButtonRelease-2>", x=350, y=280)
    p.update()
    _, ox2, oy2, _, _ = p._view()
    assert (ox2, oy2) == (ox - 50, oy - 20)


def test_crop_returns_to_fit(root):
    p = _snip(root)
    for _ in range(4):
        _wheel(p, 450, 300)
    p.drawing.crop(0, 0, 200, 150)
    p._changed()
    assert p.view_scale == pytest.approx(p._fit_scale())


def test_wheel_still_scrolls_blank_page(root):
    p = make(root, Drawing("blank"))
    s = p.view_scale
    _wheel(p, 200, 200, up=False)
    assert p.view_scale == pytest.approx(s)
