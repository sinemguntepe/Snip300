"""A4 / A3 page, page rotation, straight lines with Shift (the part that needs no screen)."""

import json

import pytest
from PIL import Image, ImageChops

import snip_render
from snip_drawing import (
    BLANK_DPI,
    Drawing,
    Ellipse,
    Line,
    Pen,
    Rect,
    Style,
    Text,
    export_geometry,
    hit,
    inside,
    rotated,
    straightened,
    text_box,
    turned_text,
)
from snip_render import measure_text, render_image, render_view, save_drawing


def _page(preset, *shapes):
    d = Drawing("blank", preset=preset)
    for s in shapes:
        d.add(s)
    return d


@pytest.mark.parametrize("preset, mm", [("a4p", (210, 297)), ("a4l", (297, 210)), ("a3p", (297, 420)),
                                        ("a3l", (420, 297))])
def test_whole_page_is_exported(preset, mm):
    g = export_geometry(_page(preset, Line((10, 10), (20, 10))), measure_text)
    assert g.dpi == BLANK_DPI and g.origin == (0.0, 0.0)
    assert (g.width_px, g.height_px) == tuple(round(v / 25.4 * 1000) for v in mm)


def test_column_pages_are_still_cut_to_the_drawing():
    g = export_geometry(_page("single", Line((10, 50), (20, 50))), measure_text)
    assert g.width_px == 3543 and g.height_px < 200


SHAPES = (
    Line((20, 30), (60, 30), Style(width_pt=2), arrow=True),
    Rect(100, 40, 150, 90),
    Ellipse(30, 120, 80, 150),
    Pen(((10, 200), (40, 220), (70, 205))),
    Text(100, 200, "Rotate me\nline 2", 14),
)


def test_rotated_page_is_the_same_picture_turned_clockwise():
    d = _page("a4p", *SHAPES)
    scale = 3
    before = render_view(d, scale, (210 * scale, 297 * scale))
    d.rotate_page()
    assert d.preset == "a4l"
    after = render_view(d, scale, (297 * scale, 210 * scale))
    expected = before.transpose(Image.Transpose.ROTATE_270)  # PIL counts counterclockwise
    diff = ImageChops.difference(after, expected).convert("L")
    # Edge smoothing changes a little when letters are turned; shape and place must stay the same.
    assert sum(diff.histogram()[128:]) < 0.001 * diff.width * diff.height
    assert before.convert("L").histogram()[0] > 0


def test_four_rotations_return_to_the_start():
    d = _page("a3l", *SHAPES)
    for _ in range(4):
        d.rotate_page()
    assert d.preset == "a3l" and d.shapes == SHAPES


def test_rotation_is_one_undo_step():
    d = _page("a4p", SHAPES[0])
    d.rotate_page()
    turned = d.shapes
    d.undo()
    assert (d.preset, d.shapes) == ("a4p", (SHAPES[0],))
    d.redo()
    assert (d.preset, d.shapes) == ("a4l", turned)


def test_undoing_a_shape_keeps_the_chosen_page():
    d = _page("single", SHAPES[0])
    d.preset = "a4p"
    d.undo()
    assert d.preset == "a4p" and d.shapes == ()


@pytest.mark.parametrize("preset", ["single", "full"])
def test_open_ended_pages_cannot_be_rotated(preset):
    d = _page(preset, SHAPES[0])
    assert not d.can_rotate
    with pytest.raises(ValueError):
        d.rotate_page()


@pytest.mark.parametrize("angle", [0, 90, 180, 270, 45, 200.5])
def test_rotated_text_is_hit_inside_its_box_only(angle):
    text = Text(100, 100, "abc", angle=angle)
    x0, y0, x1, y1 = text_box(text, 30, 5)
    if angle % 90 == 0:
        assert sorted((x1 - x0, y1 - y0)) == [5, 30]
    assert hit(text, (x0 + x1) / 2, (y0 + y1) / 2, 0.1, (30, 5))
    assert not hit(text, x1 + 1, y1 + 1, 0.1, (30, 5))


def test_rotated_text_and_page_survive_the_file():
    d = _page("a4p", SHAPES[4])
    d.rotate_page()
    e = Drawing.from_json(d.to_json())
    assert (e.preset, e.shapes) == ("a4l", d.shapes) and e.shapes[0].angle == 90


def test_version_2_file_without_angle_opens():
    data = json.loads(_page("full", SHAPES[4]).to_json())
    data["version"] = 2
    del data["shapes"][0]["angle"]
    assert Drawing.from_json(json.dumps(data)).shapes == (SHAPES[4],)


@pytest.mark.parametrize("bad", [-1, 360, float("nan"), "abc"])
def test_bad_angle_is_rejected(bad):
    data = json.loads(_page("a4p", SHAPES[4]).to_json())
    data["shapes"][0]["angle"] = bad
    with pytest.raises(ValueError):
        Drawing.from_json(json.dumps(data))


def test_strips_give_the_same_picture_as_one_piece(monkeypatch):
    d = _page("single", *(rotated(s, 90) for s in SHAPES[:2]), Pen(((5, 5), (80, 60)), Style("#ff0000", 8), True))
    monkeypatch.setattr(snip_render, "STRIP_PX", 10**6)
    whole = render_image(d)
    monkeypatch.setattr(snip_render, "STRIP_PX", 333)
    extrema = ImageChops.difference(whole, render_image(d)).getextrema()
    assert max(hi for _, hi in extrema) <= 2


def test_a4_pdf_has_the_page_size(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    save_drawing(_page("a4l", *SHAPES), tmp_path / "a.pdf")
    box = pypdf.PdfReader(tmp_path / "a.pdf").pages[0].mediabox
    assert (float(box.width), float(box.height)) == pytest.approx((297 / 25.4 * 72, 210 / 25.4 * 72), abs=0.05)


@pytest.mark.parametrize("end, expected", [((50, 12), (50, 10)), ((-50, 12), (-50, 10)), ((12, 50), (10, 50)),
                                           ((30, 30), (30, 10))])
def test_straightened(end, expected):
    assert straightened((10, 10), end) == expected


# --- turning a text and clicking a shape -------------------------------------------------------------


@pytest.mark.parametrize("angle", [30, 90, 217, 270, 360, -45])
def test_turned_text_keeps_its_centre(angle):
    text = Text(50, 60, "abc", angle=10)
    new = turned_text(text, angle, 30, 5)
    for a, b in zip(_centre(text), _centre(new)):
        assert a == pytest.approx(b)
    assert new.angle == angle % 360


def _centre(text):
    x0, y0, x1, y1 = text_box(text, 30, 5)
    return (x0 + x1) / 2, (y0 + y1) / 2


def test_slanted_text_is_not_hit_in_the_corners_of_its_box():
    text = Text(100, 100, "abc", angle=45)
    x0, y0, x1, y1 = text_box(text, 30, 5)
    assert not hit(text, x1 - 1, y0 + 1, 0.1, (30, 5))


def test_slanted_text_is_drawn_inside_its_box_and_survives_the_file():
    d = _page("a4p", Text(60, 60, "Slanted text", 14, angle=30))
    d = Drawing.from_json(d.to_json())
    assert d.shapes[0].angle == 30
    view = render_view(d, 4, (840, 1188)).convert("L").point(lambda v: 255 if v < 128 else 0)
    w, h = (v * 25.4 / 72 for v in measure_text("Slanted text", 14))
    box = [v * 4 for v in text_box(d.shapes[0], w, h)]
    left, top, right, bottom = view.getbbox()
    assert box[0] - 1 <= left and box[1] - 1 <= top and right <= box[2] + 1 and bottom <= box[3] + 1
    assert bottom - top > 0.6 * (box[3] - box[1])


def test_thick_lines_and_arrow_heads_are_hit_everywhere():
    line = Line((0, 0), (100, 0), Style(width_pt=10), arrow=True)
    assert hit(line, 20, 4.9, 0.1, width=10) and not hit(line, 20, 5.2, 0.1, width=10)
    assert hit(line, 52, 18, 0.1, width=10)  # corner of the arrow head
    assert not hit(line, 90, 18, 0.1, width=10)


def test_inside_only_for_closed_shapes():
    assert inside(Rect(0, 0, 10, 10), 5, 5) and not inside(Rect(0, 0, 10, 10), 11, 5)
    assert inside(Ellipse(0, 0, 10, 10), 5, 5) and not inside(Ellipse(0, 0, 10, 10), 0.5, 0.5)
    assert not inside(Line((0, 0), (10, 10)), 5, 5)


@pytest.mark.parametrize("cls", [Rect, Ellipse])
def test_fill_survives_the_file_and_the_page_rotation(cls):
    d = _page("a4p", cls(10, 10, 30, 20, Style(), "#ffd60a"), cls(10, 40, 30, 50))
    d.rotate_page()
    e = Drawing.from_json(d.to_json())
    assert e.shapes == d.shapes and [s.fill for s in e.shapes] == ["#ffd60a", None]


def test_version_4_file_without_fill_opens():
    data = json.loads(_page("a4p", SHAPES[1]).to_json())
    data["version"] = 4
    del data["shapes"][0]["fill"]
    assert Drawing.from_json(json.dumps(data)).shapes == (SHAPES[1],)


@pytest.mark.parametrize("bad", ["yellow", "#ffff", 5, ""])
def test_bad_fill_is_rejected(bad):
    data = json.loads(_page("a4p", SHAPES[1]).to_json())
    data["shapes"][0]["fill"] = bad
    with pytest.raises(ValueError):
        Drawing.from_json(json.dumps(data))
