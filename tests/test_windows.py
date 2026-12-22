"""Tests that run only on Windows: DPI awareness, virtual screen capture, clipboard.

Note: the clipboard test replaces the current clipboard content with a small test image.
"""

import ctypes
import json
import os
import struct
import subprocess
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

import tkinter as tk
from ctypes import wintypes

from PIL import Image

import snip_platform as plat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(code: str) -> str:
    """Runs in a separate process, because DPI awareness can be set only once per process."""
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_enable_dpi_awareness_sets_per_monitor():
    code = (
        "import ctypes, snip_platform as p; p.enable_dpi_awareness(); "
        "v = ctypes.c_int(); ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(v)); "
        "print(v.value)"
    )
    assert _run(code) == "2"


def test_grab_matches_virtual_screen_metrics():
    code = (
        "import ctypes, json, snip_platform as p; p.enable_dpi_awareness(); "
        "img, o = p.grab_virtual_screen(); m = ctypes.windll.user32.GetSystemMetrics; "
        "print(json.dumps([list(img.size), list(o), [m(78), m(79)], [m(76), m(77)]]))"
    )
    size, origin, metrics_size, metrics_origin = json.loads(_run(code))
    assert size == metrics_size
    assert origin == metrics_origin


def _read_clipboard_dib_header() -> bytes:
    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    assert user32.OpenClipboard(None)
    try:
        handle = user32.GetClipboardData(8)  # CF_DIB
        assert handle
        ptr = kernel32.GlobalLock(handle)
        assert ptr
        try:
            return ctypes.string_at(ptr, 40)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def test_clipboard_round_trip_has_300_dpi():
    root = tk.Tk()
    try:
        plat.copy_image_to_clipboard(Image.new("RGB", (37, 11), "red"), hwnd=int(root.wm_frame(), 16))
        header = _read_clipboard_dib_header()
    finally:
        root.destroy()
    _, w, h, _, _, _, _, xppm, yppm = struct.unpack_from("<IiiHHIIii", header, 0)
    assert (w, h) == (37, 11)
    assert xppm == yppm == 11811
