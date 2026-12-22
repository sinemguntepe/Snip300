import os
import sys

import pytest
from PIL import Image

import snip_platform as plat
from snip_platform import crop_region, monitor_at, normalize_rect

NO_SCREEN = sys.platform != "win32" and not os.environ.get("DISPLAY")

MONS = [
    {"left": 0, "top": 0, "width": 1920, "height": 1080},
    {"left": -1920, "top": 0, "width": 1920, "height": 1080},
]


def test_normalize_rect_reversed_drag():
    assert normalize_rect(300, 200, 100, 50) == (100, 50, 300, 200)


def test_normalize_rect_forward_drag():
    assert normalize_rect(10, 20, 30, 40) == (10, 20, 30, 40)


def test_monitor_at_secondary_left_of_primary():
    assert monitor_at((-10, 5), MONS) is MONS[1]


def test_monitor_at_primary():
    assert monitor_at((0, 0), MONS) is MONS[0]


def test_monitor_at_right_edge_is_exclusive():
    assert monitor_at((-1, 0), MONS) is MONS[1]


def test_monitor_at_outside_falls_back_to_first():
    assert monitor_at((99999, 0), MONS) is MONS[0]


def test_crop_region_negative_origin():
    img = Image.new("RGB", (3840, 1080), "red")
    img.paste((0, 0, 255), (1920, 0, 3840, 1080))
    left = crop_region(img, (-1920, 0), (-1920, 0, -1910, 10))
    right = crop_region(img, (-1920, 0), (0, 0, 10, 10))
    assert left.size == right.size == (10, 10)
    assert left.getcolors() == [(100, (255, 0, 0))]
    assert right.getcolors() == [(100, (0, 0, 255))]


@pytest.mark.skipif(NO_SCREEN, reason="no screen")
def test_grab_virtual_screen_matches_monitor_geometry():
    img, origin = plat.grab_virtual_screen()
    with plat._MSS() as s:
        m = s.monitors[0]
    assert img.mode == "RGB"
    assert img.size == (m["width"], m["height"])
    assert origin == (m["left"], m["top"])


@pytest.mark.skipif(NO_SCREEN, reason="no screen")
def test_list_monitors_excludes_virtual_screen():
    mons = plat.list_monitors()
    assert len(mons) >= 1
    assert all({"left", "top", "width", "height"} <= set(m) for m in mons)


@pytest.mark.skipif(sys.platform == "win32", reason="behavior outside Windows")
def test_clipboard_not_supported_off_windows():
    assert plat.CLIPBOARD_SUPPORTED is False
    with pytest.raises(NotImplementedError):
        plat.copy_image_to_clipboard(Image.new("RGB", (2, 2)))


@pytest.mark.skipif(sys.platform == "win32", reason="behavior outside Windows")
def test_enable_dpi_awareness_is_noop_off_windows():
    assert plat.enable_dpi_awareness() is None


@pytest.mark.skipif(sys.platform == "win32", reason="behavior outside Windows")
def test_clipboard_accepts_window_handle():
    with pytest.raises(NotImplementedError):
        plat.copy_image_to_clipboard(Image.new("RGB", (2, 2)), hwnd=1234)


def test_set_app_user_model_id_only_on_windows():
    # Taskbar icon: a process id is set on Windows, nothing happens on other systems
    assert plat.set_app_user_model_id("Snip300.App") is (sys.platform == "win32")
