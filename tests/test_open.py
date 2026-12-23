"""Opening PNG, JPEG, TIFF and PDF files (no window)."""

import cairo
import pytest
from PIL import Image

import snip_open
from snip_drawing import Drawing, Rect, Style
from snip_open import PictureError, PictureFile, is_picture, open_filetypes
from snip_render import save_drawing


def read(path, number=1):
    f = PictureFile(path)
    try:
        return f.page(number)
    finally:
        f.close()


def two_colors():
    img = Image.new("RGB", (400, 300), (200, 30, 30))
    img.paste((30, 30, 200), (200, 0, 400, 300))
    return img


@pytest.mark.parametrize("name", ["a.png", "a.PNG", "a.jpg", "a.jpeg", "a.tif", "a.tiff"])
def test_pictures_keep_their_pixels(tmp_path, name):
    two_colors().save(tmp_path / name, dpi=(72, 72))
    img = read(tmp_path / name)
    assert img.mode == "RGB" and img.size == (400, 300)
    assert all(abs(a - b) <= 3 for a, b in zip(img.getpixel((50, 50)), (200, 30, 30)))


@pytest.mark.parametrize("preset, width", [("single", 1063), ("full", 2244), ("original", 400)])
def test_own_pdf_has_the_same_pixel_size_again(tmp_path, preset, width):
    save_drawing(Drawing("image", two_colors(), preset), tmp_path / "ş ı.pdf")
    img = read(tmp_path / "ş ı.pdf")
    assert img.mode == "RGB" and img.size == (width, round(300 * width / 400))
    r, g, b = img.getpixel((width // 4, 20))
    assert r > 180 and g < 60 and b < 60


def test_pdf_pages(tmp_path):
    path = tmp_path / "p.pdf"
    surface = cairo.PDFSurface(str(path), 72, 144)  # 1 × 2 inches
    ctx = cairo.Context(surface)
    for color in ((1, 0, 0), (0, 0, 1)):
        ctx.set_source_rgb(*color)
        ctx.paint()
        ctx.show_page()
    surface.finish()
    f = PictureFile(path)
    assert f.pages == 2
    assert f.page(1).size == (300, 600) and f.page(1).getpixel((9, 9)) == (255, 0, 0)
    assert f.page(2).getpixel((9, 9)) == (0, 0, 255)
    f.close()


def test_tiff_pages(tmp_path):
    first, second = Image.new("RGB", (50, 40), "red"), Image.new("RGB", (60, 30), "blue")
    first.save(tmp_path / "t.tif", save_all=True, append_images=[second])
    f = PictureFile(tmp_path / "t.tif")
    assert f.pages == 2 and f.page(2).size == (60, 30) and f.page(1).getpixel((5, 5)) == (255, 0, 0)
    f.close()


def test_transparent_parts_become_white(tmp_path):
    img = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
    img.paste((255, 0, 0, 255), (0, 0, 10, 20))
    img.save(tmp_path / "a.png")
    out = read(tmp_path / "a.png")
    assert out.getpixel((15, 5)) == (255, 255, 255) and out.getpixel((5, 5)) == (255, 0, 0)


def test_16_bit_gray_is_not_clipped(tmp_path):
    img = Image.new("I;16", (10, 10), 32768)
    img.save(tmp_path / "g.png")
    img.save(tmp_path / "g.tif")
    for name in ("g.png", "g.tif"):
        assert abs(read(tmp_path / name).getpixel((5, 5))[0] - 128) <= 1


def test_photo_is_turned_as_the_camera_says(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: turn by 90°
    two_colors().save(tmp_path / "e.jpg", exif=exif)
    assert read(tmp_path / "e.jpg").size == (300, 400)


@pytest.mark.parametrize("name", ["x.png", "x.jpg", "x.tif", "x.pdf"])
@pytest.mark.parametrize("data", [b"", b"not a picture"])
def test_bad_file(tmp_path, name, data):
    (tmp_path / name).write_bytes(data)
    with pytest.raises(PictureError):
        read(tmp_path / name)


@pytest.mark.parametrize("name", ["c.png", "c.jpg", "c.tif"])
def test_cut_off_file_is_an_error_the_window_catches(tmp_path, name):
    Image.effect_noise((300, 300), 80).save(tmp_path / name)
    data = (tmp_path / name).read_bytes()
    (tmp_path / name).write_bytes(data[: len(data) // 2])
    with pytest.raises((OSError, ValueError)):
        read(tmp_path / name)


def test_too_large_picture_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(snip_open, "MAX_PIXELS", 1000)
    two_colors().save(tmp_path / "a.png")
    save_drawing(Drawing("image", two_colors(), "original"), tmp_path / "a.pdf")
    for name in ("a.png", "a.pdf"):
        with pytest.raises(PictureError, match="too large"):
            read(tmp_path / name)


def test_file_is_released_after_reading(tmp_path):
    for name in ("a.png", "a.tif", "a.pdf"):
        d = Drawing("image", two_colors(), "original")
        d.add(Rect(10, 10, 60, 60, Style()))
        save_drawing(d, tmp_path / name)
        read(tmp_path / name)
        (tmp_path / name).unlink()


def test_file_types():
    first = open_filetypes()[0][1].split()
    assert set(first) == {"*.snip300", "*.png", "*.jpg", "*.jpeg", "*.tif", "*.tiff", "*.pdf"}
    assert all(is_picture("a" + p[1:].upper()) for p in first if p != "*.snip300")
    assert not is_picture("a.snip300")
