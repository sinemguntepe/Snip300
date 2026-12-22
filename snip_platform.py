"""Snip300 platform layer: DPI awareness, screen capture, monitors, clipboard."""

from __future__ import annotations

import sys
import threading
import time

import mss
from PIL import Image

from snip_core import DPI, dib_bytes
from snip_i18n import t

Rect = tuple[int, int, int, int]  # left, top, right, bottom (screen coordinates)

# mss 10+ recommends the `mss.MSS` class; older versions only have `mss.mss`.
_MSS = getattr(mss, "MSS", None) or mss.mss

CLIPBOARD_SUPPORTED: bool = sys.platform == "win32"


def enable_dpi_awareness() -> None:
    """Makes the process per-monitor DPI-aware on Windows.

    Must be called before the Tk window is created. Window coordinates then match the
    physical pixels (the ones mss captures) also when scaling is 125% / 150%.
    mss uses the same setting (2).
    """
    if sys.platform != "win32":
        return None
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
    return None


def set_app_user_model_id(app_id: str) -> bool:
    """Windows: registers the process as an application separate from Python, so the taskbar shows the program's
    own logo (instead of the pythonw icon). Call it before the Tk window. False outside Windows."""
    if sys.platform != "win32":
        return False
    import ctypes

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError):
        return False
    return True


ALT_S = (0x0001, 0x53)  # MOD_ALT, virtual-key code of S
ESC = (0, 0x1B)  # VK_ESCAPE


class Hotkey:
    """Listens for one key combination system-wide, whichever window has the focus (Windows RegisterHotKey).

    Source: Microsoft Learn, RegisterHotKey / WM_HOTKEY; MOD_NOREPEAT = 0x4000.
    PrtScn is not used for capturing: Windows opens its own snipping tool with it.
    The registration belongs to the thread that receives the messages; Tk swallows this message in its own
    loop, so a separate thread listens. Tk is never touched from that thread: a press sets the `pressed`
    event and the window polls it. Only this shortcut is reported, no other key is seen. If another program
    already has the shortcut, `active` stays False.
    """

    def __init__(self, combination: tuple[int, int]) -> None:
        self._combination = combination  # (modifiers, virtual-key code)
        self.pressed = threading.Event()
        self.active = False
        self._thread_id = 0
        self._ready = threading.Event()
        if sys.platform == "win32":
            self._thread = threading.Thread(target=self._listen, name="Hotkey", daemon=True)
            self._thread.start()
            self._ready.wait(2)

    def _listen(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._thread_id = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        modifiers, key = self._combination
        self.active = bool(user32.RegisterHotKey(None, 1, 0x4000 | modifiers, key))
        self._ready.set()
        if not self.active:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:  # WM_QUIT: 0
            if msg.message == 0x0312:  # WM_HOTKEY
                self.pressed.set()
        user32.UnregisterHotKey(None, 1)
        self.active = False

    def stop(self) -> None:
        """Releases the shortcut; it works in other programs again."""
        if self.active:
            import ctypes

            ctypes.windll.user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
            self._thread.join(2)


def window_enabled(hwnd: int) -> bool:
    """Whether the window accepts input; False while a save / open / warning dialog is open above it."""
    if sys.platform != "win32":
        return True
    import ctypes

    return bool(ctypes.windll.user32.IsWindowEnabled(ctypes.c_void_p(hwnd)))


def grab_virtual_screen() -> tuple[Image.Image, tuple[int, int]]:
    """Image of the virtual screen covering all monitors, and its origin (left, top)."""
    with _MSS() as sct:
        m = sct.monitors[0]
        shot = sct.grab(m)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        return img, (m["left"], m["top"])


def list_monitors() -> list[dict]:
    """Physical monitors (without the virtual screen)."""
    with _MSS() as sct:
        return [
            {k: m[k] for k in ("left", "top", "width", "height")}
            for m in sct.monitors[1:]
        ]


def monitor_at(point: tuple[int, int], monitors: list[dict]) -> dict:
    """The monitor containing the point; the first monitor if none does."""
    x, y = point
    for m in monitors:
        if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
            return m
    return monitors[0]


def normalize_rect(x0: int, y0: int, x1: int, y1: int) -> Rect:
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def crop_region(img: Image.Image, origin: tuple[int, int], rect: Rect) -> Image.Image:
    """Cuts a rectangle in screen coordinates out of an image whose origin is `origin`."""
    ox, oy = origin
    left, top, right, bottom = rect
    return img.crop((left - ox, top - oy, right - ox, bottom - oy))


def copy_image_to_clipboard(img: Image.Image, hwnd: int | None = None, dpi: int = DPI) -> None:
    """Puts the image on the Windows clipboard as CF_DIB (with 300 dpi in the header).

    `hwnd`: the window that will own the clipboard. Microsoft states that SetClipboardData
    may fail if the clipboard is opened with a NULL window, so a window must be given.
    """
    if not CLIPBOARD_SUPPORTED:
        raise NotImplementedError(t("clip.unsupported"))
    import ctypes
    from ctypes import wintypes

    CF_DIB = 8
    GMEM_MOVEABLE = 0x0002

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    data = dib_bytes(img, dpi)

    # The memory is prepared BEFORE opening the clipboard: on an error its current content is not lost.
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise MemoryError(t("clip.alloc"))
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        raise MemoryError(t("clip.lock"))
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)

    for _ in range(10):  # the clipboard may be open in another program
        if user32.OpenClipboard(hwnd):
            break
        time.sleep(0.05)
    else:
        kernel32.GlobalFree(handle)
        raise OSError(t("clip.open"))
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_DIB, handle):
            kernel32.GlobalFree(handle)
            raise OSError(t("clip.write"))
        # On success the memory belongs to the system and is not freed.
    finally:
        user32.CloseClipboard()
