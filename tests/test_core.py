import struct
from datetime import datetime

import pytest
from PIL import Image

from snip_core import (
    DPI,
    PRESETS,
    SINGLE_COLUMN_PX,
    default_filename,
    dib_bytes,
    prepare_output,
    preset_label,
    print_size_cm,
    save_image,
    target_size,
    warnings_for,
)


def _png_phys(path):
    data = path.read_bytes()
    i = data.index(b"pHYs")
    return struct.unpack(">IIB", data[i + 4 : i + 13])


def test_constants_match_journal_table():
    assert DPI == 300
    assert SINGLE_COLUMN_PX == 1063
    assert PRESETS == {"single": 1063, "full": 2244, "original": None}
    assert list(PRESETS) == ["single", "full", "original"]


def test_preset_labels_english():
    assert [preset_label(k) for k in PRESETS] == ["Single column (90 mm)", "Full page (190 mm)", "Original size"]


def test_upscale_warning_english():
    assert "1.66" in warnings_for(640, 1063)[0]


def test_unknown_extension_message_english(tmp_path):
    with pytest.raises(ValueError, match="Unsupported file extension: .gif"):
        save_image(Image.new("RGB", (10, 10)), tmp_path / "a.gif")


def test_target_size_single_column():
    assert target_size(1920, 1080, 1063) == (1063, 598)


def test_target_size_full_page():
    assert target_size(1200, 800, 2244) == (2244, 1496)


def test_target_size_original():
    assert target_size(640, 480, None) == (640, 480)


def test_target_size_height_never_zero():
    assert target_size(5000, 1, 1063) == (1063, 1)


def test_print_size_cm():
    w, h = print_size_cm(1063, 2244)
    assert abs(w - 9.0) < 0.01
    assert abs(h - 19.0) < 0.01


def test_warning_when_upscaling():
    msgs = warnings_for(640, 1063)
    assert len(msgs) == 1
    assert "1.66" in msgs[0]


def test_no_warning_when_downscaling():
    assert warnings_for(1920, 1063) == []


def test_no_warning_when_exact():
    assert warnings_for(1063, 1063) == []


def test_warning_when_original_narrower_than_single_column():
    msgs = warnings_for(800, None)
    assert len(msgs) == 1
    assert "1063" in msgs[0]


def test_no_warning_when_original_wide_enough():
    assert warnings_for(1500, None) == []


def test_prepare_output_converts_to_rgb():
    assert prepare_output(Image.new("RGBA", (640, 480)), 1063).mode == "RGB"


def test_prepare_output_resizes_to_target():
    assert prepare_output(Image.new("RGB", (640, 480)), 1063).size == (1063, 797)


def test_prepare_output_original_keeps_pixels():
    assert prepare_output(Image.new("RGB", (640, 480)), None).size == (640, 480)


def test_save_png_writes_300_dpi(tmp_path):
    p = tmp_path / "a.png"
    save_image(Image.new("RGB", (1063, 500), "white"), p)
    assert _png_phys(p) == (11811, 11811, 1)
    with Image.open(p) as im:
        assert im.size == (1063, 500)
        assert abs(im.info["dpi"][0] - 300) < 0.01
        assert abs(im.info["dpi"][1] - 300) < 0.01


def test_save_png_writes_given_dpi(tmp_path):
    p = tmp_path / "a.png"
    save_image(Image.new("RGB", (10, 10), "white"), p, dpi=1000)
    assert _png_phys(p) == (39370, 39370, 1)


def test_save_tiff_and_jpg_write_given_dpi(tmp_path):
    save_image(Image.new("RGB", (10, 10)), tmp_path / "a.tif", dpi=1000)
    save_image(Image.new("RGB", (10, 10)), tmp_path / "a.jpg", dpi=1000)
    with Image.open(tmp_path / "a.tif") as im:
        assert tuple(im.info["dpi"]) == (1000, 1000)
    with Image.open(tmp_path / "a.jpg") as im:
        assert im.info["jfif_density"] == (1000, 1000)


def test_dib_bytes_given_dpi():
    d = dib_bytes(Image.new("RGB", (20, 10)), dpi=1000)
    assert struct.unpack_from("<ii", d, 24) == (39370, 39370)


def test_save_tiff_writes_300_dpi_uncompressed(tmp_path):
    p = tmp_path / "a.tif"
    save_image(Image.new("RGB", (100, 50), "white"), p)
    with Image.open(p) as im:
        assert im.format == "TIFF"
        assert tuple(im.info["dpi"]) == (300, 300)
        assert im.tag_v2[296] == 2  # ResolutionUnit = inch
        assert im.info["compression"] == "raw"


def test_save_jpg_writes_300_dpi(tmp_path):
    p = tmp_path / "a.jpg"
    save_image(Image.new("RGB", (100, 50), "white"), p)
    with Image.open(p) as im:
        assert im.format == "JPEG"
        assert im.info["jfif_density"] == (300, 300)
        assert im.info["jfif_unit"] == 1


@pytest.mark.parametrize(
    "name, fmt",
    [("a.PNG", "PNG"), ("b.TIF", "TIFF"), ("c.TIFF", "TIFF"), ("d.JPEG", "JPEG"), ("e.Jpg", "JPEG")],
)
def test_save_extension_case_insensitive(tmp_path, name, fmt):
    p = tmp_path / name
    save_image(Image.new("RGB", (10, 10)), p)
    with Image.open(p) as im:
        assert im.format == fmt
        assert abs(im.info["dpi"][0] - 300) < 0.01


def test_save_rejects_unknown_extension(tmp_path):
    with pytest.raises(ValueError):
        save_image(Image.new("RGB", (10, 10)), tmp_path / "a.gif")


def test_save_converts_rgba_for_jpg(tmp_path):
    p = tmp_path / "a.jpg"
    save_image(Image.new("RGBA", (10, 10)), p)
    with Image.open(p) as im:
        assert im.mode == "RGB"


def test_default_filename():
    assert default_filename(datetime(2026, 12, 18, 14, 30, 5)) == "Snip300_2026-12-18_14-30-05.png"


def test_default_filename_other_extension():
    assert default_filename(datetime(2026, 1, 2, 3, 4, 5), ".tif") == "Snip300_2026-01-02_03-04-05.tif"


def test_dib_bytes_has_300_dpi_header():
    d = dib_bytes(Image.new("RGB", (20, 10), "red"))
    bi_size, w, h, planes, bits, comp, size_img, xppm, yppm = struct.unpack_from("<IiiHHIIii", d, 0)
    assert bi_size == 40
    assert (w, h) == (20, 10)
    assert bits == 24
    assert xppm == yppm == 11811
