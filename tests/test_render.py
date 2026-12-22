import struct

import pytest
from PIL import Image
from pypdf import PdfReader

from snip_drawing import Drawing, Ellipse, EmptyDrawingError, Line, Pen, Rect, Style, Text
from snip_render import measure_text, render_image, render_view, save_drawing, save_filetypes


def _png_phys(path):
    data = path.read_bytes()
    i = data.index(b"pHYs")
    return struct.unpack(">IIB", data[i + 4 : i + 13])


def _line_drawing():
    d = Drawing(mode="blank")
    d.add(Line((10, 30), (80, 30), Style(width_pt=1.0)))
    return d


def test_render_blank_line_position():
    img = render_image(_line_drawing())
    assert img.width == 3543
    x = round(45 * 1000 / 25.4)
    column = [img.getpixel((x, y))[0] for y in range(img.height)]
    assert min(column) < 60  # there is a line
    assert img.getpixel((x, 5)) == (255, 255, 255)  # the space at the top is white


def test_save_blank_formats_share_size_and_1000_dpi(tmp_path):
    d = _line_drawing()
    for name in ("a.png", "a.tif", "a.jpg"):
        save_drawing(d, tmp_path / name)
    sizes = set()
    for name in ("a.png", "a.tif", "a.jpg"):
        with Image.open(tmp_path / name) as im:
            sizes.add(im.size)
            assert round(im.info["dpi"][0]) == 1000
    assert len(sizes) == 1
    assert _png_phys(tmp_path / "a.png") == (39370, 39370, 1)


def test_save_image_mode_png_is_300_dpi(tmp_path):
    d = Drawing(mode="image", background=Image.new("RGB", (1920, 1000), "white"), preset="single")
    d.add(Rect(100, 100, 500, 400, Style("#ff0000", 2.0)))
    save_drawing(d, tmp_path / "b.png")
    assert _png_phys(tmp_path / "b.png") == (11811, 11811, 1)
    with Image.open(tmp_path / "b.png") as im:
        assert im.size == (1063, 554)


def test_pdf_embeds_font_and_keeps_turkish_text(tmp_path):
    d = Drawing(mode="blank")
    d.add(Text(10, 10, "Çekirdek ş ğ ı İ", 9))
    p = tmp_path / "c.pdf"
    save_drawing(d, p)
    data = p.read_bytes()
    assert any(k in data for k in (b"/FontFile2", b"/FontFile3", b"/FontFile"))
    page = PdfReader(p).pages[0]
    assert "Çekirdek ş ğ ı İ" in page.extract_text()
    assert float(page.mediabox.width) == pytest.approx(90 / 25.4 * 72, abs=0.1)


def test_pdf_image_mode_embeds_picture(tmp_path):
    d = Drawing(mode="image", background=Image.new("RGB", (800, 600), (0, 0, 255)), preset="original")
    p = tmp_path / "d.pdf"
    save_drawing(d, p)
    assert b"/Image" in p.read_bytes()
    assert float(PdfReader(p).pages[0].mediabox.width) == pytest.approx(800 / 300 * 72, abs=0.1)


def test_save_empty_blank_raises(tmp_path):
    with pytest.raises(EmptyDrawingError):
        save_drawing(Drawing(mode="blank"), tmp_path / "e.png")
    assert not (tmp_path / "e.png").exists()


def test_dashed_line_has_gaps():
    d = Drawing(mode="blank")
    d.add(Line((10, 30), (80, 30), Style(width_pt=2.0, dash="dashed")))
    img = render_image(d)
    y = img.height // 2
    row = [img.getpixel((x, y))[0] for x in range(round(12 * 1000 / 25.4), round(78 * 1000 / 25.4))]
    assert min(row) < 80 and max(row) > 200  # both ink and gaps


def test_highlighter_is_translucent():
    bg = Image.new("RGB", (400, 200), (0, 0, 0))
    d = Drawing(mode="image", background=bg, preset="original")
    d.add(Pen(((20, 100), (380, 100)), Style("#ffd60a", 12.0), highlighter=True))
    px = render_image(d).getpixel((200, 100))
    assert 0 < px[0] < 255 * 0.6  # yellow, but the black background shows (translucent)


def test_highlighter_self_overlap_is_single_layer():
    bg = Image.new("RGB", (400, 200), "white")
    d = Drawing(mode="image", background=bg, preset="original")
    d.add(Pen(((50, 100), (350, 100), (50, 100)), Style("#1f5fbf", 12.0), highlighter=True))
    once = Drawing(mode="image", background=bg, preset="original")
    once.add(Pen(((50, 100), (350, 100)), Style("#1f5fbf", 12.0), highlighter=True))
    assert render_image(d).getpixel((200, 100)) == render_image(once).getpixel((200, 100))


def test_fonts_measure_differently():
    assert measure_text("Wide text", 10, "Courier New")[0] != measure_text("Wide text", 10, "Arial")[0]


def test_render_view_size_and_page_edge():
    d = Drawing(mode="blank")
    img = render_view(d, scale=5.0, size=(600, 300))
    assert img.size == (600, 300)
    assert img.getpixel((10, 10)) == (255, 255, 255)  # inside the page
    assert img.getpixel((590, 10)) == (230, 230, 230)  # right of 90 mm × 5 = 450 px


def test_pdf_highlighter_keeps_transparency(tmp_path):
    d = Drawing(mode="image", background=Image.new("RGB", (400, 200), "white"), preset="original")
    d.add(Pen(((20, 100), (380, 100)), Style("#ffd60a", 12.0), highlighter=True))
    p = tmp_path / "h.pdf"
    save_drawing(d, p)
    data = p.read_bytes()
    assert b"/ExtGState" in data and (b"/ca" in data or b"/SMask" in data)  # the transparency is written to the PDF


def test_render_view_reuses_scaled_background(monkeypatch):
    bg = Image.new("RGB", (400, 300), "white")
    d = Drawing(mode="image", background=bg, preset="original")
    calls = []
    orig = Image.Image.resize
    monkeypatch.setattr(Image.Image, "resize", lambda self, *a, **k: calls.append(1) or orig(self, *a, **k))
    render_view(d, 0.5, (200, 150))
    render_view(d, 0.5, (200, 150))
    assert len(calls) == 1


def test_ellipse_after_text_has_no_extra_line():
    """No line is drawn from the end of the text to the ellipse."""
    d = Drawing("blank", preset="a4p")
    ellipse = Ellipse(120, 120, 160, 150, Style(width_pt=2))
    d.add(ellipse)
    alone = render_view(d, 3, (630, 891))
    d.shapes = (Text(20, 20, "label", 14), ellipse)
    both = render_view(d, 3, (630, 891))
    box = (150, 90, 630, 891)  # the area outside the text
    assert both.crop(box).tobytes() == alone.crop(box).tobytes()


@pytest.mark.parametrize("cls", [Rect, Ellipse])
def test_fill_is_drawn_inside_with_the_outline_on_top(cls):
    d = Drawing("blank", preset="a4p")
    d.add(cls(50, 50, 100, 90, Style("#0000ff", 6), "#ffd60a"))
    d.add(cls(120, 50, 170, 90, Style("#0000ff", 6)))
    view = render_view(d, 4, (840, 1188))
    assert view.getpixel((300, 280)) == (255, 214, 10)
    assert view.getpixel((203, 280)) == (0, 0, 255)  # the inner half of the outline lies over the fill
    assert view.getpixel((580, 280)) == (255, 255, 255)  # not filled


def test_fill_is_in_the_pdf_too(tmp_path):
    d = Drawing("blank")
    d.add(Rect(10, 10, 50, 40, Style(), "#ff0000"))
    save_drawing(d, tmp_path / "f.pdf")
    content = PdfReader(tmp_path / "f.pdf").pages[0].get_contents().get_data()
    assert b"1 0 0 rg" in content


def test_editable_drawing_is_a_separate_choice(tmp_path):
    d = Drawing(mode="blank")
    d.add(Rect(10, 10, 40, 30, Style()))
    save_drawing(d, tmp_path / "a.png")
    assert [p.name for p in tmp_path.iterdir()] == ["a.png"]
    save_drawing(d, tmp_path / "b.snip300")
    assert Drawing.from_json((tmp_path / "b.snip300").read_text(encoding="utf-8")).shapes == d.shapes
    assert "*.snip300" in dict(save_filetypes()).values()
