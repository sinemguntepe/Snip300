"""Blank page window: status line, save / open / copy, the question about unsaved marks.

Drawing interactions (tools, select / move / delete, eraser, text) are in tests/test_markup.py.
"""

import pytest

from snip_draw import DrawingWindow
from snip_drawing import Ellipse, Line, Rect, Style, Text
from snip_markup import PALETTE
from tests.gui_helpers import _shown, click, drag, key, type_zoom


def make(root, w=900, h=600):
    win = DrawingWindow(root)
    win.geometry(f"{w}x{h}")
    _shown(win.panel)
    win.update()
    return win


def _with_rect(root):
    win = make(root)
    win.panel.set_tool("rect")
    drag(win.panel, (100, 50), (300, 150))
    return win


def test_status_empty_then_size(root):
    win = make(root)
    assert win.status_var.get() == "The drawing is empty"
    win.panel.set_tool("line")
    drag(win.panel, (100, 300), (800, 300))
    assert win.status_var.get().startswith("Output: 3543 × ")
    assert "1000 dpi" in win.status_var.get()


def test_small_text_warning(root):
    win = make(root)
    win.panel.set_tool("text")
    win.panel.text_size_var.set(6)
    win.update()
    assert "6 pt" in win.warning_var.get()


def test_save_png_writes_only_the_image(root, tmp_path):
    win = _with_rect(root)
    assert win.save_to(str(tmp_path / "s.png")) is True
    assert [p.name for p in tmp_path.iterdir()] == ["s.png"]
    assert win.status_var.get() == "Saved: s.png"
    assert not win.drawing.is_dirty


def test_save_empty_writes_nothing(root, tmp_path):
    win = make(root)
    assert win.save_to(str(tmp_path / "s.png")) is False
    assert list(tmp_path.iterdir()) == []
    assert win.status_var.get() == "The drawing is empty"


def test_save_error_shows_message_and_writes_nothing(root, tmp_path, monkeypatch):
    import snip_draw

    calls = []
    monkeypatch.setattr(snip_draw.messagebox, "showerror", lambda *a, **k: calls.append(a))
    win = _with_rect(root)
    assert win.save_to(str(tmp_path / "missing" / "s.png")) is False
    assert len(calls) == 1 and not (tmp_path / "missing").exists()


def test_open_round_trip(root, tmp_path):
    win = _with_rect(root)
    assert win.save_to(str(tmp_path / "s.snip300")) is True
    assert [p.name for p in tmp_path.iterdir()] == ["s.snip300"] and not win.drawing.is_dirty
    other = make(root)
    assert other.open_from(str(tmp_path / "s.snip300")) is True
    assert other.drawing.shapes == win.drawing.shapes and other.panel.drawing is other.drawing


def test_open_bad_file_keeps_current_drawing(root, tmp_path, monkeypatch):
    import snip_draw

    monkeypatch.setattr(snip_draw.messagebox, "showerror", lambda *a, **k: None)
    (tmp_path / "x.snip300").write_text("{broken", encoding="utf-8")
    win = _with_rect(root)
    before = win.drawing.shapes
    assert win.open_from(str(tmp_path / "x.snip300")) is False
    assert win.drawing.shapes == before


def test_save_dialog_keeps_text_still_being_typed(root, tmp_path, monkeypatch):
    import snip_draw

    out = tmp_path / "t.png"
    monkeypatch.setattr(snip_draw.filedialog, "asksaveasfilename", lambda **k: str(out))
    win = make(root)
    win.panel.set_tool("text")
    click(win.panel, 50, 40)
    win.panel._text_editor.insert("1.0", "abc")
    win.save_dialog()
    assert len(win.drawing.shapes) == 1 and win.drawing.shapes[0].text == "abc"
    assert out.exists()


def test_copy_keeps_text_still_being_typed(root, monkeypatch):
    import snip_draw

    got = []
    monkeypatch.setattr(snip_draw, "CLIPBOARD_SUPPORTED", True)
    monkeypatch.setattr(snip_draw, "copy_image_to_clipboard", lambda img, hwnd=None, dpi=300: got.append(dpi))
    win = make(root)
    win.panel.set_tool("text")
    click(win.panel, 50, 40)
    win.panel._text_editor.insert("1.0", "abc")
    win.copy_to_clipboard()
    assert len(win.drawing.shapes) == 1
    assert got == [1000]


def test_close_with_unsaved_marks_asks(root, monkeypatch):
    import snip_draw

    monkeypatch.setattr(snip_draw.messagebox, "askyesnocancel", lambda *a, **k: None)
    win = _with_rect(root)
    assert win.close() is False and win.winfo_exists()


def test_blank_page_scrolls_when_drawing_is_tall(root):
    win = make(root, 900, 500)
    win.drawing.add(Rect(10, 10, 30, 400, Style()))
    win.panel.redraw()
    region = [float(v) for v in win.panel.canvas.cget("scrollregion").split()]
    assert region[3] > win.panel.canvas.winfo_height()


def test_open_asks_before_discarding_unsaved_marks(root, tmp_path, monkeypatch):
    import snip_draw

    asked = []
    monkeypatch.setattr(snip_draw.messagebox, "askyesnocancel", lambda *a, **k: asked.append(1) or None)
    src = _with_rect(root)
    src.save_to(str(tmp_path / "s.snip300"))
    win = _with_rect(root)  # unsaved mark
    before = win.drawing.shapes
    assert win.open_from(str(tmp_path / "s.snip300")) is False
    assert asked and win.drawing.shapes == before


# --- page size, rotation, Shift ---------------------------------------------------------------------

SHIFT = 0x0001


def _shift_drag(win, start, end, state=SHIFT):
    c = win.panel.canvas
    c.event_generate("<ButtonPress-1>", x=start[0], y=start[1])
    c.event_generate("<B1-Motion>", x=end[0], y=end[1], state=state | 0x0100)
    c.event_generate("<ButtonRelease-1>", x=end[0], y=end[1], state=state | 0x0100)
    win.update()


def test_a4_page_fits_the_window_and_is_exported_whole(root):
    win = make(root)
    win.page_var.set("a4p")
    win.update()
    s, ox, oy, vw, vh = win.panel._view()
    c = win.panel.canvas
    assert ox >= 0 and oy >= 0 and vw <= c.winfo_width() and vh <= c.winfo_height()
    assert vh / vw == pytest.approx(297 / 210, rel=0.01)
    win.panel.set_tool("line")
    drag(win.panel, (ox + 20, oy + 20), (ox + 60, oy + 20))
    assert win.drawing.shapes[0].p1 == pytest.approx((20 / s, 20 / s))  # relative to the corner of the page
    assert win.status_var.get().startswith("Output: 8268 × 11693 px")


def test_a4_after_scrolling_a_long_page_starts_at_the_top(root):
    win = make(root)
    win.drawing.add(Rect(10, 10, 50, 400, Style()))
    win.panel.redraw()
    win.panel.canvas.yview_moveto(1)
    win.page_var.set("a4l")
    win.update()
    assert win.panel.canvas.canvasy(0) == 0


def test_wheel_zooms_a4_page_and_ctrl_e_fits(root):
    from tests.gui_helpers import key

    win = make(root)
    win.page_var.set("a4p")
    win.update()
    fit = win.panel.view_scale
    win.panel.canvas.event_generate("<MouseWheel>", x=300, y=200, delta=120)
    assert win.panel.view_scale > fit
    key(win, "<Control-e>")
    assert win.panel.view_scale == pytest.approx(fit)


def test_zoom_box_in_the_drawing_window(root):
    win = make(root)
    panel = win.panel
    assert panel.zoom_var.get().endswith("%")
    assert all(b.instate(["disabled"]) for b in panel.zoom_buttons)  # this page always fills the width
    win.page_var.set("a4p")
    win.update()
    assert not any(b.instate(["disabled"]) for b in panel.zoom_buttons)
    fitted = panel.zoom_var.get()
    panel.canvas.event_generate("<MouseWheel>", x=300, y=200, delta=120)
    assert panel.zoom_var.get() != fitted
    type_zoom(win, "100")
    assert panel.view_scale == pytest.approx(win.winfo_fpixels("1m"))  # 100% = printed size
    assert panel.zoom_var.get() == "100%"


def test_bottom_row_stays_visible_in_a_small_window(root):
    win = make(root, 900, 400)
    entry = win.panel.zoom_entry
    assert entry.winfo_viewable()
    assert entry.winfo_rooty() + entry.winfo_height() <= win.winfo_rooty() + win.winfo_height()


def test_rotate_button_only_for_a4_and_a3(root):
    win = make(root)
    assert win.panel._rotate_btn.instate(["disabled"])
    win.page_var.set("a3p")
    win.update()
    win.panel._rotate_btn.invoke()
    assert (win.drawing.preset, win.page_var.get()) == ("a3l", "a3l")
    assert win.panel._page_btn.cget("text") == "A3 landscape"
    win.panel.undo()
    assert (win.drawing.preset, win.page_var.get()) == ("a3p", "a3p")


@pytest.mark.parametrize("tool", ["line", "arrow"])
def test_shift_keeps_lines_straight(root, tool):
    win = make(root)
    win.panel.set_tool(tool)
    # different starting points: two presses at the same point count as a double-click
    _shift_drag(win, (100, 100), (300, 130))
    _shift_drag(win, (400, 100), (430, 300))
    _shift_drag(win, (100, 250), (300, 280), state=0)
    flat, upright, free = win.drawing.shapes
    assert flat.p1[1] == flat.p2[1] and flat.p2[0] > flat.p1[0]
    assert upright.p1[0] == upright.p2[0] and upright.p2[1] > upright.p1[1]
    assert free.p1[1] != free.p2[1]


def test_shift_does_not_change_rectangles(root):
    win = make(root)
    win.panel.set_tool("rect")
    _shift_drag(win, (100, 100), (300, 130))
    r = win.drawing.shapes[0]
    assert r.y1 > r.y0 and r.x1 > r.x0


def test_rotated_text_can_be_selected_and_edited(root):
    win = make(root)
    win.page_var.set("a4p")
    win.drawing.add(Text(50, 50, "hello", 14))
    win.panel.rotate_page()
    win.update()
    s, ox, oy, _, _ = win.panel._view()
    x0, y0, x1, y1 = win.panel._bbox(win.drawing.shapes[0])
    px, py = round((x0 + x1) / 2 * s + ox), round((y0 + y1) / 2 * s + oy)
    win.panel.edit_text_at(px, py)
    win.panel._text_editor.insert("end", " world")
    win.panel.finish_text()
    assert win.drawing.shapes[0].text == "hello world" and win.drawing.shapes[0].angle == 90


# --- click to select, turning a text, light / dark mode ---------------------------------------------


def _px(win, x, y):
    s, ox, oy, _, _ = win.panel._view()
    return round(x * s + ox), round(y * s + oy)


@pytest.mark.parametrize("tool", ["pen", "line", "arrow", "rect", "ellipse", "highlighter", "text"])
def test_clicking_a_shape_with_a_drawing_tool_selects_it(root, tool):
    win = make(root)
    win.drawing.add(Rect(10, 10, 40, 30, Style()))
    win.drawing.add(Text(50, 10, "label", 14))
    win.panel.set_tool(tool)
    target = 1 if tool == "text" else 0
    click(win.panel, *(_px(win, 53, 12) if target else _px(win, 10, 20)))
    assert win.panel.selected == target and win.panel.tool_var.get() == "select"
    assert len(win.drawing.shapes) == 2


def test_dragging_from_a_shape_still_draws(root):
    win = make(root)
    win.drawing.add(Rect(10, 10, 40, 30, Style()))
    win.panel.set_tool("line")
    drag(win.panel, _px(win, 10, 20), _px(win, 60, 40))
    assert len(win.drawing.shapes) == 2 and win.panel.tool_var.get() == "line"


def test_text_and_dots_can_be_put_inside_a_box(root):
    win = make(root)
    win.drawing.add(Rect(10, 10, 40, 30, Style()))
    win.panel.set_tool("pen")
    click(win.panel, *_px(win, 20, 20))
    assert len(win.drawing.shapes) == 2
    win.panel.set_tool("text")
    click(win.panel, *_px(win, 30, 15))
    assert win.panel._text_editor is not None


def test_click_inside_nested_boxes_selects_the_smaller(root):
    win = make(root)
    win.drawing.add(Rect(20, 20, 40, 30, Style()))
    win.drawing.add(Rect(10, 10, 60, 45, Style()))
    win.panel.set_tool("select")
    click(win.panel, *_px(win, 30, 25))
    assert win.panel.selected == 0
    click(win.panel, *_px(win, 50, 40))
    assert win.panel.selected == 1
    click(win.panel, *_px(win, 80, 50))
    assert win.panel.selected is None


def test_eraser_does_not_delete_a_box_from_inside(root):
    win = make(root)
    win.drawing.add(Rect(10, 10, 60, 45, Style()))
    win.panel.set_tool("eraser")
    drag(win.panel, _px(win, 25, 25), _px(win, 40, 30))
    assert len(win.drawing.shapes) == 1


def _selected_text(root):
    win = make(root)
    win.page_var.set("a4l")
    win.drawing.add(Text(100, 100, "rotate me", 14))
    win.panel.set_tool("select")
    win.update()
    click(win.panel, *_px(win, 105, 102))
    assert win.panel.selected == 0
    return win


def test_angle_menu_turns_the_selected_text_about_its_centre(root):
    win = _selected_text(root)
    before = win.panel._bbox(win.drawing.shapes[0])
    win.panel.angle_var.set(90)
    after = win.panel._bbox(win.drawing.shapes[0])
    assert win.drawing.shapes[0].angle == 90
    assert before[0] + before[2] == pytest.approx(after[0] + after[2])
    assert before[1] + before[3] == pytest.approx(after[1] + after[3])
    win.panel.undo()
    assert win.drawing.shapes[0].angle == 0


@pytest.mark.parametrize("state, expected", [(0, 40), (SHIFT, 45)])
def test_dragging_the_handle_turns_the_text(root, state, expected):
    import math

    win = _selected_text(root)
    x, y = win.panel._handle(win.drawing.shapes[0])[1]
    x0, y0, x1, y1 = win.panel._bbox(win.drawing.shapes[0])
    cx, cy = _px(win, (x0 + x1) / 2, (y0 + y1) / 2)
    r, a = 200, math.radians(40)
    _shift_drag(win, (round(x), round(y)), (round(cx + r * math.sin(a)), round(cy - r * math.cos(a))), state)
    assert win.drawing.shapes[0].angle == pytest.approx(expected, abs=2)
    assert win.panel.angle_var.get() == round(win.drawing.shapes[0].angle)


def test_new_text_uses_the_chosen_angle_and_starts_flat_again(root):
    win = make(root)
    win.panel.set_tool("text")
    win.panel.angle_var.set(270)
    click(win.panel, 200, 200)
    win.panel._text_editor.insert("1.0", "up")
    win.panel.finish_text()
    assert win.drawing.shapes[0].angle == 270
    win.panel.set_tool("text")
    assert win.panel.angle_var.get() == 0


@pytest.mark.parametrize("ink, paper", [("#000000", "#ffffff"), ("#ffffff", "#404040"), ("#ffd60a", "#404040")])
def test_typed_text_is_visible_in_dark_mode(root, ink, paper):
    import snip_theme

    snip_theme.set_theme(root, "dark")
    win = make(root)
    win.panel.set_tool("text")
    win.panel.set_color(ink)
    click(win.panel, 100, 100)
    editor = win.panel._text_editor
    assert (editor.cget("foreground"), editor.cget("background")) == (ink, paper)
    snip_theme._dark = False


def test_widths_go_up_to_10_pt(root):
    win = make(root)
    menu = win.panel._width_menu
    assert menu.entrycget(menu.index("end"), "label") == "10.0 pt"


def test_toolbar_fits_with_the_text_tool(root):
    win = DrawingWindow(root)
    _shown(win.panel)
    win.panel.set_tool("text")
    win.update()
    assert win.panel.winfo_children()[0].winfo_reqwidth() <= win.winfo_width()


# --- fill ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("tool, cls", [("rect", Rect), ("ellipse", Ellipse)])
def test_new_shapes_get_the_chosen_fill(root, tool, cls):
    win = make(root)
    win.panel.set_tool(tool)
    assert win.panel._fill_btn.winfo_manager() == "pack"
    drag(win.panel, _px(win, 10, 10), _px(win, 30, 30))
    win.panel._fill_menu.invoke(1 + PALETTE.index("#ffd60a"))
    drag(win.panel, _px(win, 40, 10), _px(win, 60, 30))
    assert [type(s) for s in win.drawing.shapes] == [cls, cls]
    assert [s.fill for s in win.drawing.shapes] == [None, "#ffd60a"]


def test_fill_control_is_only_shown_for_boxes(root):
    win = make(root)
    for tool in ("pen", "line", "arrow", "text", "highlighter", "eraser", "select"):
        win.panel.set_tool(tool)
        assert win.panel._fill_btn.winfo_manager() == ""


def test_window_is_wide_enough_for_every_toolbar(root):
    win = DrawingWindow(root)
    _shown(win.panel)
    for tool in ("text", "rect"):
        win.panel.set_tool(tool)
        win.update()
        assert win.panel.winfo_reqwidth() <= win.winfo_width()


def test_fill_of_a_selected_box_changes_and_is_undone(root):
    win = make(root)
    win.drawing.add(Rect(10, 10, 40, 30, Style("#d62828", 2.0)))
    win.panel.set_tool("select")
    click(win.panel, *_px(win, 25, 20))
    win.panel.set_fill("#2a9d3f")
    assert win.drawing.shapes[0] == Rect(10, 10, 40, 30, Style("#d62828", 2.0), "#2a9d3f")
    win.panel.set_color("#000000")  # the line color does not change the fill
    assert win.drawing.shapes[0].fill == "#2a9d3f"
    win.panel._fill_menu.invoke(0)
    assert win.drawing.shapes[0].fill is None
    win.panel.undo()
    assert win.drawing.shapes[0].fill == "#2a9d3f"


def test_filled_box_is_a_surface(root):
    """A click inside a filled shape finds it, not what lies under it; the eraser deletes it from inside too."""
    win = make(root)
    panel = win.panel
    win.drawing.add(Line((15, 20), (35, 20), Style()))
    win.drawing.add(Rect(10, 10, 40, 30, Style(), "#ffd60a"))
    win.drawing.add(Ellipse(20, 15, 30, 25, Style()))
    assert panel._hit_index(17, 20, interior=True) == 1
    assert panel._hit_index(25, 22, interior=True) == 2  # the small ellipse above it
    assert panel._hit_index(25, 22) == 1  # eraser: the ellipse is not filled, so the fill is hit
    assert panel._clicked_shape("pen", 17, 20) is None  # a dot can be placed on the fill
    panel.set_tool("eraser")
    click(panel, *_px(win, 14, 14))
    assert len(win.drawing.shapes) == 2


# --- bring to front / send to back --------------------------------------------------------------------


def _right_click(win, x, y, monkeypatch):
    """Right-click; the menu is not opened on screen (an open menu would block the test). Returns whether it opened."""
    opened = []
    monkeypatch.setattr(win.panel._shape_menu, "tk_popup", lambda *a: opened.append(a))
    px, py = _px(win, x, y)
    win.panel.canvas.event_generate("<ButtonPress-3>", x=px, y=py)
    win.panel.canvas.event_generate("<ButtonRelease-3>", x=px, y=py)
    win.update()
    return bool(opened)


def _covered_text(root):
    """A filled box drawn over a text."""
    win = make(root)
    win.drawing.add(Text(20, 15, "label", 14))
    win.drawing.add(Rect(10, 10, 60, 45, Style(), "#ffd60a"))
    return win


def test_right_click_sends_a_covering_box_to_the_back(root, monkeypatch):
    win = _covered_text(root)
    text, box = win.drawing.shapes
    win.panel.set_tool("pen")
    assert _right_click(win, 22, 17, monkeypatch)
    menu = win.panel._shape_menu
    assert win.panel.selected == 1 and win.panel.tool_var.get() == "select"
    assert (menu.entrycget(0, "state"), menu.entrycget(1, "state")) == ("disabled", "normal")
    menu.invoke(1)
    assert win.drawing.shapes == (box, text) and win.panel.selected == 0
    assert win.panel._hit_index(22, 17, interior=True) == 1  # the text can be selected now
    win.panel.undo()
    assert win.drawing.shapes == (text, box)


def test_right_click_on_the_empty_page_opens_nothing(root, monkeypatch):
    win = _covered_text(root)
    assert not _right_click(win, 80, 50, monkeypatch)


def test_page_up_and_page_down_keys(root):
    win = _covered_text(root)
    text, box = win.drawing.shapes
    win.panel._select_shape(1)
    key(win, "<Next>")
    assert win.drawing.shapes == (box, text) and win.panel.selected == 0
    key(win, "<Prior>")
    assert win.drawing.shapes == (text, box) and win.panel.selected == 1
