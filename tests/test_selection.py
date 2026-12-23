"""Selecting marks: a drawing tool stays active after a click, and a frame selects several marks."""

import pytest

from snip_drawing import Line, Rect, Style, Text
from tests.gui_helpers import click, drag, key
from tests.test_draw_window import _px, _right_click, make

BLUE = Style("#1f6fd1", 3.0, "dashed")


def _line_and_text(root, tool):
    win = make(root)
    win.drawing.add(Line((10, 20), (40, 20), BLUE))
    win.drawing.add(Text(50, 10, "label", 14))
    win.panel.set_tool(tool)
    return win


@pytest.mark.parametrize("tool", ["pen", "highlighter", "line", "arrow", "rect", "ellipse"])
def test_drawing_goes_on_after_selecting_a_shape(root, tool):
    win = _line_and_text(root, tool)
    p = win.panel
    own = p._style_state()
    click(p, *_px(win, 25, 20))
    assert p.selected == 0 and p.tool_var.get() == tool
    drag(p, _px(win, 10, 35), _px(win, 60, 45))
    assert len(win.drawing.shapes) == 3 and p.selection == ()
    assert p._style_state() == own  # the style of the selected line is not taken over
    assert win.drawing.shapes[2].style.width_pt == (8.0 if tool == "highlighter" else 1.0)


def test_text_tool_goes_on_after_selecting_a_text(root):
    win = _line_and_text(root, "text")
    click(win.panel, *_px(win, 53, 12))
    assert win.panel.selected == 1
    click(win.panel, *_px(win, 20, 40))
    assert win.panel._text_editor is not None and win.panel.text_size_var.get() == 8


def test_click_beside_the_selected_shape_only_ends_the_selection(root):
    win = _line_and_text(root, "pen")
    click(win.panel, *_px(win, 25, 20))
    click(win.panel, *_px(win, 25, 40))
    assert win.panel.selection == () and len(win.drawing.shapes) == 2
    click(win.panel, *_px(win, 60, 40))  # a dot, as usual
    assert len(win.drawing.shapes) == 3


def test_quick_second_press_at_the_same_place_draws(root):
    """Tk reports it as a double click; it must not be swallowed."""
    win = _line_and_text(root, "pen")
    click(win.panel, *_px(win, 60, 40))
    drag(win.panel, _px(win, 60, 40), _px(win, 80, 45))
    assert len(win.drawing.shapes) == 4 and len(win.drawing.shapes[3].points) >= 2


def test_double_click_leaves_one_dot(root):
    win = _line_and_text(root, "pen")
    click(win.panel, *_px(win, 60, 40))
    click(win.panel, *_px(win, 60, 40))
    assert len(win.drawing.shapes) == 3


def test_selected_shape_moves_by_its_line_with_a_drawing_tool(root):
    win = _line_and_text(root, "line")
    click(win.panel, *_px(win, 25, 20))
    drag(win.panel, _px(win, 25, 20), _px(win, 25, 30))
    assert len(win.drawing.shapes) == 2 and win.panel.selected == 0
    assert win.drawing.shapes[0].p1 == pytest.approx((10, 30), abs=0.3)


def test_drawing_inside_a_selected_box(root):
    win = make(root)
    win.drawing.add(Rect(10, 10, 60, 45, Style()))
    win.panel.set_tool("line")
    click(win.panel, *_px(win, 30, 30))
    assert win.panel.selected == 0
    drag(win.panel, _px(win, 20, 20), _px(win, 40, 20))
    assert len(win.drawing.shapes) == 2 and win.drawing.shapes[0].x0 == 10


def test_color_chosen_for_the_selected_shape_stays_with_the_pen(root):
    win = _line_and_text(root, "pen")
    click(win.panel, *_px(win, 25, 20))
    win.panel.set_color("#d62828")
    assert win.drawing.shapes[0].style == Style("#d62828", 3.0, "dashed")
    drag(win.panel, _px(win, 10, 35), _px(win, 60, 45))
    assert win.drawing.shapes[2].style == Style("#d62828", 1.0, "solid")


def test_delete_key_keeps_the_drawing_tool(root):
    win = _line_and_text(root, "pen")
    click(win.panel, *_px(win, 25, 20))
    key(win, "<Delete>")
    assert len(win.drawing.shapes) == 1 and win.panel.tool_var.get() == "pen"
    assert win.panel.pen_width_var.get() == 1.0


# --- several marks ------------------------------------------------------------------------------------


def _three(root):
    """A line and a text next to each other, a box further down; the first two are framed."""
    win = make(root)
    for shape in (Line((10, 10), (30, 10), Style()), Text(35, 8, "label", 14), Rect(10, 40, 30, 50, Style())):
        win.drawing.add(shape)
    win.panel.set_tool("select")
    drag(win.panel, _px(win, 60, 25), _px(win, 5, 4))
    assert win.panel.selection == (0, 1) and win.panel.selected is None
    return win


def test_frame_selects_only_shapes_completely_inside(root):
    win = _three(root)
    drag(win.panel, _px(win, 5, 30), _px(win, 20, 55))  # half of the box
    assert win.panel.selection == ()
    assert not win.panel.canvas.find_withtag("preview")


def test_framed_shapes_move_together_in_one_undo_step(root):
    win = _three(root)
    before = win.drawing.shapes
    drag(win.panel, _px(win, 20, 10), _px(win, 30, 15))
    line, text, box = win.drawing.shapes
    assert line.p1 == pytest.approx((20, 15), abs=0.3) and (text.x, text.y) == pytest.approx((45, 13), abs=0.3)
    assert box == before[2] and win.panel.selection == (0, 1)
    win.panel.undo()
    assert win.drawing.shapes == before


def test_framed_shapes_are_deleted_in_one_undo_step(root):
    win = _three(root)
    key(win, "<Delete>")
    assert [type(s) for s in win.drawing.shapes] == [Rect] and win.panel.selection == ()
    win.panel.undo()
    assert len(win.drawing.shapes) == 3


def test_color_applies_to_all_framed_shapes(root):
    win = _three(root)
    win.panel.set_color("#2a9d3f")
    line, text, box = win.drawing.shapes
    assert line.style.color == text.color == "#2a9d3f" and box.style.color == "#000000"
    assert text.size_pt == 14 and line.style.width_pt == 1.0  # nothing else changes
    win.panel.undo()
    assert win.drawing.shapes[0].style.color == "#000000"


def test_page_keys_and_menu_reorder_all_framed_shapes(root, monkeypatch):
    win = _three(root)
    line, text, box = win.drawing.shapes
    key(win, "<Prior>")
    assert win.drawing.shapes == (box, line, text) and win.panel.selection == (1, 2)
    assert _right_click(win, 20, 10, monkeypatch) and win.panel.selection == (1, 2)
    menu = win.panel._shape_menu
    assert (menu.entrycget(0, "state"), menu.entrycget(1, "state")) == ("disabled", "normal")
    menu.invoke(1)
    assert win.drawing.shapes == (line, text, box) and win.panel.selection == (0, 1)


def test_click_on_a_framed_shape_leaves_only_that_one(root):
    win = _three(root)
    click(win.panel, *_px(win, 20, 10))
    assert win.panel.selection == (0,)


def test_frame_can_start_inside_an_unfilled_box(root):
    win = make(root)
    win.drawing.add(Rect(5, 5, 80, 50, Style()))
    win.drawing.add(Line((20, 20), (40, 20), Style()))
    win.panel.set_tool("select")
    drag(win.panel, _px(win, 10, 10), _px(win, 60, 30))
    assert win.panel.selection == (1,) and win.drawing.shapes[0].x0 == 5
    click(win.panel, *_px(win, 70, 40))
    drag(win.panel, _px(win, 70, 40), _px(win, 73, 42))  # selected: it moves from inside too
    assert win.drawing.shapes[0].x0 == pytest.approx(8, abs=0.3)
