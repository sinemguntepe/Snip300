import json

import pytest
from PIL import Image

from snip_drawing import (
    DRAWING_EXT,
    DRAWING_PATTERNS,
    Drawing,
    Ellipse,
    EmptyDrawingError,
    Line,
    Pen,
    Rect,
    Style,
    Text,
    arrow_head,
    export_geometry,
    hit,
    moved,
)


def test_rect_corners_normalized():
    r = Rect(30, 15, 10, 5, Style())
    assert (r.x0, r.y0, r.x1, r.y1) == (10, 5, 30, 15)


def test_moved_rect_and_text():
    assert moved(Rect(10, 5, 30, 15, Style()), 2, 3) == Rect(12, 8, 32, 18, Style())
    assert moved(Text(1, 1, "a"), 1, 0) == Text(2, 1, "a")


def test_arrow_head_tip_at_p2():
    pts = arrow_head((0, 0), (10, 0), width_units=1.0)
    assert pts[0] == (10, 0)
    assert {round(p[0], 6) for p in pts[1:]} == {5.0}
    assert sorted(round(p[1], 6) for p in pts[1:]) == [-2.0, 2.0]


def test_hit_line_and_rect_edges():
    line = Line((0, 0), (10, 0), Style())
    assert hit(line, 5, 0.4, tol=0.5) and not hit(line, 5, 2, tol=0.5)
    rect = Rect(0, 0, 10, 10, Style())
    assert hit(rect, 0.2, 5, tol=0.5) and not hit(rect, 5, 5, tol=0.5)


def test_hit_text_box():
    assert hit(Text(0, 0, "abc"), 1, 1, tol=0.5, text_size=(6, 3))


def test_add_undo_redo():
    d = Drawing(mode="blank")
    d.add(Rect(0, 0, 1, 1, Style()))
    d.undo()
    assert d.shapes == () and d.can_redo
    d.redo()
    assert len(d.shapes) == 1


def test_undo_delete_restores_same_shape():
    d = Drawing(mode="blank")
    s = Line((1, 2), (3, 4), Style("#ff0000", 2.0), arrow=True)
    d.add(s)
    d.delete(0)
    d.undo()
    assert d.shapes == (s,)
    d.redo()
    assert d.shapes == ()


def test_new_change_clears_redo():
    d = Drawing(mode="blank")
    d.add(Rect(0, 0, 1, 1, Style()))
    d.undo()
    d.add(Ellipse(0, 0, 1, 1, Style()))
    assert not d.can_redo


def test_json_round_trip_blank():
    d = Drawing(mode="blank", preset="full")
    d.add(Pen(((0, 0), (1, 1)), Style()))
    d.add(Text(5, 5, "Çekirdek şğıİ", 9))
    e = Drawing.from_json(d.to_json())
    assert (e.mode, e.preset, e.shapes) == ("blank", "full", d.shapes)
    assert not e.can_undo


def test_json_round_trip_keeps_background():
    img = Image.new("RGB", (40, 20), (10, 200, 30))
    e = Drawing.from_json(Drawing(mode="image", background=img).to_json())
    assert e.background.size == (40, 20) and e.background.getpixel((5, 5)) == (10, 200, 30)


def test_from_json_rejects_foreign_file():
    with pytest.raises(ValueError):
        Drawing.from_json(json.dumps({"language": "tr"}))
    with pytest.raises(ValueError):
        Drawing.from_json("{broken")


def fake_measure(text, size_pt):
    return (len(text) * size_pt * 0.5, size_pt * 1.2)


def test_blank_single_and_full_widths():
    for preset, px in (("single", 3543), ("full", 7480)):
        d = Drawing(mode="blank", preset=preset)
        d.add(Rect(10, 10, 20, 20, Style()))
        g = export_geometry(d, fake_measure)
        assert (g.width_px, g.dpi) == (px, 1000)


def test_blank_crop_uses_content_and_margins():
    d = Drawing(mode="blank")
    d.add(Line((10, 30), (80, 30), Style(width_pt=1.0)))
    g = export_geometry(d, fake_measure)
    half = 1.0 * 25.4 / 72 / 2
    assert g.origin == pytest.approx((0, 30 - half - 2.0))
    assert g.height_px == round((2 * half + 4.0) * 1000 / 25.4)


def test_blank_crop_includes_text_box():
    d = Drawing(mode="blank")
    d.add(Text(5, 50, "abcd", 10))
    g = export_geometry(d, fake_measure)
    h_mm = 10 * 1.2 * 25.4 / 72
    assert g.height_px == round((h_mm + 4.0) * 1000 / 25.4)


def test_empty_drawing_raises():
    with pytest.raises(EmptyDrawingError):
        export_geometry(Drawing(mode="blank"), fake_measure)


def test_image_mode_downscales_to_preset():
    d = Drawing(mode="image", background=Image.new("RGB", (1920, 1000)), preset="single")
    g = export_geometry(d, fake_measure)
    assert (g.width_px, g.height_px, g.dpi) == (1063, 554, 300)


def test_image_mode_upscales_to_preset():
    d = Drawing(mode="image", background=Image.new("RGB", (800, 600)), preset="full")
    g = export_geometry(d, fake_measure)
    assert (g.width_px, g.height_px) == (2244, round(600 * 2244 / 800))


def test_image_mode_empty_is_fine():
    d = Drawing(mode="image", background=Image.new("RGB", (800, 600)), preset="original")
    assert export_geometry(d, fake_measure).width_px == 800


def test_v2_fields_round_trip():
    d = Drawing(mode="blank")
    d.add(Line((0, 0), (5, 5), Style("#d62828", 2.0, "dashed")))
    d.add(Pen(((0, 0), (1, 1)), Style("#ffd60a", 8.0), highlighter=True))
    d.add(Text(1, 1, "σ = F/A", 9, "#000000", "Times New Roman"))
    assert Drawing.from_json(d.to_json()).shapes == d.shapes


def test_reads_version_1_file():
    v1 = {
        "format": "snip300-drawing", "version": 1, "mode": "blank", "preset": "single", "background_png": None,
        "shapes": [
            {"type": "line", "p1": [0, 0], "p2": [1, 1], "arrow": False, "color": "#000000", "width_pt": 1.0},
            {"type": "pen", "points": [[0, 0], [1, 1]], "color": "#000000", "width_pt": 1.0},
            {"type": "text", "x": 1, "y": 1, "text": "a", "size_pt": 8, "color": "#000000"},
        ],
    }
    s = Drawing.from_json(json.dumps(v1)).shapes
    assert s[0].style.dash == "solid" and s[1].highlighter is False and s[2].font == "Arial"


def test_delete_many_and_clear_are_single_undo_steps():
    d = Drawing(mode="blank")
    for i in range(3):
        d.add(Rect(i, i, i + 1, i + 1, Style()))
    d.delete_many([0, 2])
    assert len(d.shapes) == 1
    d.undo()
    assert len(d.shapes) == 3
    d.clear()
    assert d.shapes == ()
    d.undo()
    assert len(d.shapes) == 3


def test_dirty_tracking():
    d = Drawing(mode="blank")
    assert not d.is_dirty
    d.add(Rect(0, 0, 1, 1, Style()))
    assert d.is_dirty
    d.mark_saved()
    assert not d.is_dirty
    d.undo()
    assert d.is_dirty


def test_crop_moves_shapes_and_crops_background():
    d = Drawing("image", Image.new("RGB", (400, 300), "white"), "original")
    d.add(Rect(100, 100, 200, 150, Style()))
    d.crop(50, 40, 350, 260)
    assert d.background.size == (300, 220)
    assert (d.shapes[0].x0, d.shapes[0].y0) == (50, 60)


def test_crop_undo_restores_background_and_shapes():
    bg = Image.new("RGB", (400, 300), "white")
    d = Drawing("image", bg, "original")
    d.add(Rect(100, 100, 200, 150, Style()))
    d.crop(50, 40, 350, 260)
    d.undo()
    assert d.background is bg and d.shapes[0].x0 == 100
    d.redo()
    assert d.background.size == (300, 220)


def test_crop_too_small_or_blank_raises():
    with pytest.raises(ValueError):
        Drawing("image", Image.new("RGB", (400, 300)), "original").crop(10, 10, 11, 11)
    with pytest.raises(ValueError):
        Drawing("blank").crop(0, 0, 10, 10)


def test_crop_marks_dirty():
    d = Drawing("image", Image.new("RGB", (400, 300)), "original")
    d.crop(0, 0, 200, 200)
    assert d.is_dirty


def test_cropped_drawing_round_trip():
    d = Drawing("image", Image.new("RGB", (400, 300), "white"), "original")
    d.add(Rect(100, 100, 200, 150, Style()))
    d.crop(50, 40, 350, 260)
    e = Drawing.from_json(d.to_json())
    assert e.background.size == (300, 220) and e.shapes == d.shapes


def test_drawing_file_uses_snip300_name():
    assert DRAWING_EXT == ".snip300"
    assert DRAWING_PATTERNS == "*.snip300"
    assert json.loads(Drawing("blank").to_json())["format"] == "snip300-drawing"


def test_reorder_to_front_and_back_is_one_undo_step():
    d = Drawing(mode="blank")
    a, b, c = (Rect(i, i, i + 1, i + 1, Style()) for i in range(3))
    for s in (a, b, c):
        d.add(s)
    assert d.reorder(0, front=True) == 2 and d.shapes == (b, c, a)
    assert d.reorder(1, front=False) == 0 and d.shapes == (c, b, a)
    d.undo()
    assert d.shapes == (b, c, a)
    d.undo()
    assert d.shapes == (a, b, c)


def test_reorder_in_place_leaves_no_undo_step():
    d = Drawing(mode="blank")
    d.add(Rect(0, 0, 1, 1, Style()))
    d.mark_saved()
    assert d.reorder(0, front=True) == 0 and d.reorder(0, front=False) == 0
    d.undo()
    assert d.shapes == ()  # one step: adding


def test_reorder_many_keeps_the_order_and_is_one_undo_step():
    d = Drawing("blank")
    shapes = [Rect(i, 0, i + 1, 1, Style()) for i in range(4)]
    for s in shapes:
        d.add(s)
    assert d.reorder_many((2, 0), True) == (2, 3)
    assert d.shapes == (shapes[1], shapes[3], shapes[0], shapes[2])
    d.undo()
    assert d.shapes == tuple(shapes)
    assert d.reorder_many((0, 1), False) == (0, 1)  # already at the back: no undo step
    d.undo()
    assert len(d.shapes) == 3
