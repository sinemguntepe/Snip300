import os
import sys
import time

import pytest

if sys.platform != "win32" and not os.environ.get("DISPLAY"):
    pytest.skip("no screen (run with xvfb-run)", allow_module_level=True)

import tkinter as tk

from PIL import Image

import snip300
from snip_drawing import Drawing, Rect, Style
from tests.gui_helpers import click, key, type_zoom
from tests.gui_helpers import drag as drag_panel


def fake_grab():
    img = Image.new("RGB", (800, 600), (200, 30, 30))
    img.paste((30, 30, 200), (400, 0, 800, 600))
    return img, (0, 0)


def fake_monitors():
    return [{"left": 0, "top": 0, "width": 640, "height": 480}]


def pump(root, until, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if until():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def app(monkeypatch, tmp_path):
    # Tests must not show a real error dialog or write to the real error log.
    monkeypatch.setattr(snip300.messagebox, "showerror", lambda *a, **k: None)
    monkeypatch.setattr(snip300.tempfile, "gettempdir", lambda: str(tmp_path))
    root = tk.Tk()
    a = snip300.App(root, grab=fake_grab, monitors=fake_monitors)
    a.delay_var.set(0)
    root.update()
    yield a
    root.destroy()


def open_overlay(app):
    app.new_capture()
    assert pump(app.root, lambda: app.overlay is not None and app.overlay.winfo_viewable())
    return app.overlay


def drag(overlay, start, end):
    c = overlay.canvas
    c.event_generate("<ButtonPress-1>", x=start[0], y=start[1])
    c.event_generate("<B1-Motion>", x=end[0], y=end[1])
    c.event_generate("<ButtonRelease-1>", x=end[0], y=end[1])


def test_new_capture_hides_main_window(app):
    open_overlay(app)
    assert app.root.state() == "withdrawn"


def test_rectangle_capture_to_preview(app):
    ov = open_overlay(app)
    drag(ov, (100, 100), (400, 300))
    assert pump(app.root, lambda: app.preview is not None)
    assert app.overlay is None
    assert app.preview.image.size == (300, 200)


def test_reversed_drag_gives_same_region(app):
    ov = open_overlay(app)
    drag(ov, (400, 300), (100, 100))
    assert pump(app.root, lambda: app.preview is not None)
    assert app.preview.image.size == (300, 200)


def test_escape_restores_main_window(app):
    ov = open_overlay(app)
    ov.canvas.focus_force()
    app.root.update()
    ov.canvas.event_generate("<Escape>")
    assert pump(app.root, lambda: app.overlay is None)
    assert app.preview is None
    assert pump(app.root, lambda: app.root.state() == "normal")


def test_escape_cancels_the_selection_without_the_focus(app):
    ov = open_overlay(app)
    ov._esc.pressed.set()  # what the system-wide listener reports
    assert pump(app.root, lambda: app.overlay is None)
    assert app.preview is None and app.root.state() == "normal"
    assert not ov._esc.active  # Esc works in other programs again


def test_click_with_a_small_hand_movement_is_cancel(app):
    ov = open_overlay(app)
    drag(ov, (50, 50), (54, 53))
    assert pump(app.root, lambda: app.overlay is None)
    assert app.preview is None


def test_tiny_selection_is_cancel(app):
    ov = open_overlay(app)
    drag(ov, (50, 50), (51, 51))
    assert pump(app.root, lambda: app.overlay is None)
    assert app.preview is None
    assert pump(app.root, lambda: app.root.state() == "normal")


def test_fullscreen_mode(app):
    app.set_mode("full")
    app.new_capture()
    assert pump(app.root, lambda: app.preview is not None)
    assert app.overlay is None
    assert app.preview.image.size == (640, 480)


def test_preview_info_for_single_column(app):
    ov = open_overlay(app)
    drag(ov, (100, 100), (400, 300))
    assert pump(app.root, lambda: app.preview is not None)
    pv = app.preview
    pv.preset_var.set("single")
    app.root.update()
    assert "300 × 200 px" in pv.info_var.get()
    assert "1063 × 709 px" in pv.info_var.get()
    assert "300 dpi" in pv.info_var.get()
    assert "3.54" in pv.warning_var.get()  # 1063 / 300 = enlarged 3.54 times


def test_preview_original_size_warns_when_narrow(app):
    ov = open_overlay(app)
    drag(ov, (100, 100), (400, 300))
    assert pump(app.root, lambda: app.preview is not None)
    pv = app.preview
    pv.preset_var.set("original")
    app.root.update()
    assert "300 × 200 px, 300 dpi" in pv.info_var.get()
    assert "1063" in pv.warning_var.get()


def test_preview_save_png(app, tmp_path):
    ov = open_overlay(app)
    drag(ov, (100, 100), (400, 300))
    assert pump(app.root, lambda: app.preview is not None)
    pv = app.preview
    pv.preset_var.set("single")
    out = tmp_path / "shape.png"
    assert pv.save_to(str(out)) is True
    with Image.open(out) as im:
        assert im.size == (1063, 709)
        assert abs(im.info["dpi"][0] - 300) < 0.01


def test_save_error_shows_message(app, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(snip300.messagebox, "showerror", lambda *a, **k: calls.append(a))
    ov = open_overlay(app)
    drag(ov, (100, 100), (400, 300))
    assert pump(app.root, lambda: app.preview is not None)
    assert app.preview.save_to(str(tmp_path / "missing_folder" / "a.png")) is False
    assert len(calls) == 1


def test_closing_preview_restores_main_window(app):
    ov = open_overlay(app)
    drag(ov, (100, 100), (400, 300))
    assert pump(app.root, lambda: app.preview is not None)
    app.preview.close()
    assert pump(app.root, lambda: app.preview is None and app.root.state() == "normal")


def test_dpi_awareness_before_tk(monkeypatch):
    order = []

    class FakeTk:
        def __init__(self):
            order.append("tk")

        def mainloop(self):
            order.append("mainloop")

    monkeypatch.setattr(snip300, "enable_dpi_awareness", lambda: order.append("dpi"))
    monkeypatch.setattr(snip300, "set_app_user_model_id", lambda app_id: order.append("appid"))
    monkeypatch.setattr(snip300.tk, "Tk", FakeTk)
    monkeypatch.setattr(snip300, "set_theme", lambda root, mode: order.append("theme"))

    class FakeApp:
        def __init__(self, root):
            order.append("app")

        def start_hotkey(self, hotkey):
            order.append("hotkey")

    class FakeHotkey:
        def stop(self):
            order.append("stop")

    monkeypatch.setattr(snip300, "App", FakeApp)
    monkeypatch.setattr(snip300, "Hotkey", lambda combination: FakeHotkey())
    snip300.main()
    assert order == ["dpi", "appid", "tk", "theme", "app", "hotkey", "mainloop", "stop"]


def test_unexpected_capture_error_restores_window_and_reports(app, monkeypatch, tmp_path):
    monkeypatch.setattr(snip300.tempfile, "gettempdir", lambda: str(tmp_path))  # do not write to the real log
    calls = []
    monkeypatch.setattr(snip300.messagebox, "showerror", lambda *a, **k: calls.append(a))

    def boom():
        raise RuntimeError("no monitor found")

    app.monitors = boom
    app.set_mode("full")
    app.new_capture()
    assert pump(app.root, lambda: len(calls) == 1)
    assert "no monitor found" in calls[0][1]
    assert pump(app.root, lambda: app.root.state() == "normal")
    assert app.overlay is None and app.preview is None


def _preview(app, size):
    return snip300.PreviewWindow(app.root, Image.new("RGB", size, "white"), on_new=lambda: None, on_close=lambda r: None)


def test_preview_info_shows_scale_ratio_when_upscaling(app):
    pv = _preview(app, (300, 200))
    pv.preset_var.set("single")
    app.root.update()
    assert "scale 3.54×" in pv.info_var.get()


def test_preview_info_shows_scale_ratio_when_downscaling(app):
    pv = _preview(app, (2000, 1000))
    pv.preset_var.set("single")
    app.root.update()
    assert "scale 0.53×" in pv.info_var.get()


def test_preview_info_shows_scale_ratio_for_original(app):
    pv = _preview(app, (300, 200))
    pv.preset_var.set("original")
    app.root.update()
    assert "scale 1.00×" in pv.info_var.get()


def test_preview_info_text(app):
    pv = _preview(app, (300, 200))
    pv.preset_var.set("single")
    app.root.update()
    assert "Snip: 300 × 200 px" in pv.info_var.get()
    assert "scale 3.54×" in pv.info_var.get()
    assert "3.54" in pv.warning_var.get()


def test_main_window_is_two_stacked_rows(app):
    """Compact main window: buttons in the top row, mode and delay in the bottom row; no language selector."""
    app.root.update()
    top = {b.winfo_rooty() for b in (app._new_btn, app._draw_btn, app._open_btn)}
    assert len(top) == 1
    assert app._mode_box.winfo_rooty() > top.pop()
    assert not hasattr(app, "lang_var")


def test_copy_passes_window_handle(app, monkeypatch):
    got = []
    monkeypatch.setattr(snip300, "CLIPBOARD_SUPPORTED", True)
    monkeypatch.setattr(snip300, "copy_image_to_clipboard", lambda img, hwnd=None: got.append((img.size, hwnd)))
    pv = _preview(app, (300, 200))
    pv.preset_var.set("single")
    pv.copy_to_clipboard()
    assert len(got) == 1
    assert got[0][0] == (1063, 709)
    assert isinstance(got[0][1], int) and got[0][1] != 0


def test_preview_max_fits_small_laptop_screen():
    w, h = snip300.preview_max(1366, 768)
    assert w <= 960
    assert h <= 768 - 270  # room for the controls, the title bar and the taskbar


def test_preview_max_on_full_hd():
    assert snip300.preview_max(1920, 1080) == (960, 600)


def test_preview_initial_canvas_respects_preview_max(app, monkeypatch):
    monkeypatch.setattr(snip300, "preview_max", lambda sw, sh: (200, 100))
    pv = _preview(app, (800, 600))
    assert pv.panel.canvas.winfo_reqwidth() <= 200
    assert pv.panel.canvas.winfo_reqheight() <= 100


def test_main_window_opens_blank_drawing(app):
    win = app.open_drawing()
    assert win.drawing.mode == "blank"


def test_preview_output_without_marks_matches_old_path(app):
    img = Image.new("RGB", (300, 200))
    img.paste((200, 30, 30), (0, 0, 150, 200))
    pv = snip300.PreviewWindow(app.root, img, on_new=lambda: None, on_close=lambda r: None)
    pv.preset_var.set("single")
    assert pv.output_image().tobytes() == snip300.prepare_output(img, 1063).tobytes()


def test_preview_save_with_marks_writes_only_the_image(app, tmp_path):
    pv = _preview(app, (300, 200))
    pv.panel.set_tool("rect")
    drag_panel(pv.panel, (20, 20), (120, 90))
    assert pv.save_to(str(tmp_path / "m.png")) is True
    assert [p.name for p in tmp_path.iterdir()] == ["m.png"] and not pv.drawing.is_dirty


def test_preview_saves_an_editable_drawing_when_chosen(app, tmp_path):
    pv = _preview(app, (300, 200))
    pv.panel.set_tool("rect")
    drag_panel(pv.panel, (20, 20), (120, 90))
    assert pv.save_to(str(tmp_path / "m.snip300")) is True
    assert [p.name for p in tmp_path.iterdir()] == ["m.snip300"]
    d = Drawing.from_json((tmp_path / "m.snip300").read_text(encoding="utf-8"))
    assert d.mode == "image" and d.background.size == (300, 200) and d.shapes == pv.drawing.shapes


def test_preview_save_without_marks_writes_no_drawing_file(app, tmp_path):
    pv = _preview(app, (300, 200))
    assert pv.save_to(str(tmp_path / "n.png")) is True
    assert not (tmp_path / "n.snip300").exists()


def test_preview_saves_pdf(app, tmp_path):
    pv = _preview(app, (300, 200))
    assert pv.save_to(str(tmp_path / "p.pdf")) is True
    assert (tmp_path / "p.pdf").read_bytes().startswith(b"%PDF")


def test_close_with_unsaved_marks_asks_and_cancel_keeps_window(app, monkeypatch):
    asked = []
    monkeypatch.setattr(snip300.messagebox, "askyesnocancel", lambda *a, **k: asked.append(a) or None)
    pv = _preview(app, (300, 200))
    pv.panel.set_tool("rect")
    drag_panel(pv.panel, (20, 20), (120, 90))
    assert pv.close() is False
    assert asked and pv.winfo_exists()


def test_close_with_unsaved_marks_no_discards(app, monkeypatch):
    monkeypatch.setattr(snip300.messagebox, "askyesnocancel", lambda *a, **k: False)
    pv = _preview(app, (300, 200))
    pv.panel.set_tool("rect")
    drag_panel(pv.panel, (20, 20), (120, 90))
    assert pv.close() is True


def test_tiny_capture_preview_works(app):
    pv = _preview(app, (20, 10))
    pv.update()
    assert pv.panel.view_scale == pytest.approx(2.0)


def test_open_file_routes_by_background(app, tmp_path):
    img_d = Drawing("image", Image.new("RGB", (50, 40)), "original")
    img_d.add(Rect(1, 1, 5, 5, Style()))
    (tmp_path / "a.snip300").write_text(img_d.to_json(), encoding="utf-8")
    blank_d = Drawing("blank")
    blank_d.add(Rect(1, 1, 5, 5, Style()))
    (tmp_path / "b.snip300").write_text(blank_d.to_json(), encoding="utf-8")
    assert isinstance(app.open_file(str(tmp_path / "a.snip300")), snip300.PreviewWindow)
    assert isinstance(app.open_file(str(tmp_path / "b.snip300")), snip300.DrawingWindow)


def test_open_bad_file_shows_message(app, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(snip300.messagebox, "showerror", lambda *a, **k: calls.append(a))
    (tmp_path / "x.snip300").write_text("{broken", encoding="utf-8")
    assert app.open_file(str(tmp_path / "x.snip300")) is None
    assert len(calls) == 1


def test_new_snip_is_on_the_toolbar(app):
    called = []
    pv = snip300.PreviewWindow(app.root, Image.new("RGB", (300, 200)), on_new=lambda: called.append(1),
                                 on_close=lambda r: None)
    pv.panel.action_buttons["new"].invoke()
    assert called == [1]


def test_preview_info_follows_crop(app):
    pv = _preview(app, (400, 300))
    pv.drawing.crop(0, 0, 200, 100)
    pv.panel._changed()
    assert "Snip: 200 × 100 px" in pv.info_var.get()


def _preview_with_pending_crop(app):
    """400 × 300 snip at original size; a crop box (50, 40)–(250, 140) is drawn but not confirmed."""
    pv = _preview(app, (400, 300))
    pv.preset_var.set("original")
    pv.panel.set_tool("crop")
    app.root.update()
    s, ox, oy, _, _ = pv.panel._view()
    drag_panel(pv.panel, (ox + 50 * s, oy + 40 * s), (ox + 250 * s, oy + 140 * s))
    assert pv.panel.pending_crop is not None
    return pv


def test_save_applies_a_pending_crop_first(app, tmp_path):
    pv = _preview_with_pending_crop(app)
    out = tmp_path / "a.png"
    assert pv.save_to(str(out))
    w, h = Image.open(out).size
    assert abs(w - 200) <= 2 and abs(h - 100) <= 2
    assert pv.panel.pending_crop is None


def test_copy_applies_a_pending_crop_first(app, monkeypatch):
    copied = []
    monkeypatch.setattr(snip300, "CLIPBOARD_SUPPORTED", True)
    monkeypatch.setattr(snip300, "copy_image_to_clipboard", lambda img, **k: copied.append(img.size))
    pv = _preview_with_pending_crop(app)
    pv.copy_to_clipboard()
    (w, h), = copied
    assert abs(w - 200) <= 2 and abs(h - 100) <= 2


def test_preview_opens_at_final_icon_size(app):
    """The window must not grow after it is shown: the icon size must have settled before opening."""
    from snip_markup import icon_scale

    pv = _preview(app, (900, 500))
    app.root.update()
    px = round(pv.panel._base_icon_px * icon_scale(pv.winfo_width()))
    assert pv.panel.icon_px == px


def test_zoom_bar_shows_percentage_and_buttons_work(app):
    pv = _preview(app, (300, 200))
    assert pump(app.root, lambda: pv.panel.zoom_var.get() != "")  # the first drawing comes 50 ms later
    zoom_out, _, zoom_in = pv.panel.zoom_buttons
    fit = pv.panel.view_scale
    assert pv.panel.zoom_var.get() == f"{round(fit * 100)}%"
    zoom_in.invoke()
    pv.update()
    assert pv.panel.view_scale > fit
    assert pv.panel.zoom_var.get() == f"{round(pv.panel.view_scale * 100)}%"
    zoom_out.invoke()
    zoom_out.invoke()
    pv.update()
    assert pv.panel.view_scale < fit
    key(pv, "<Control-e>")
    assert pv.panel.view_scale == pytest.approx(fit)


@pytest.mark.parametrize("text, scale", [("100", 1.0), ("150%", 1.5), (" 62,5 % ", 0.625)])
def test_zoom_percentage_can_be_typed(app, text, scale):
    pv = _preview(app, (900, 500))
    type_zoom(pv, text)
    assert pv.panel.view_scale == pytest.approx(scale)
    assert pv.panel.zoom_var.get() == f"{round(scale * 100)}%"


@pytest.mark.parametrize("text, end", [("abc", "<Return>"), ("", "<Return>"), ("0", "<Return>"), ("-50", "<Return>"),
                                       ("nan", "<Return>"), ("400", "<Escape>")])
def test_invalid_or_cancelled_zoom_changes_nothing(app, text, end):
    pv = _preview(app, (900, 500))
    pv.update()
    before = pv.panel.view_scale
    type_zoom(pv, text, end)
    assert pv.panel.view_scale == before
    assert pv.panel.zoom_var.get() == f"{round(before * 100)}%"


def test_bottom_row_stays_visible_in_a_small_preview(app):
    pv = _preview(app, (900, 500))
    pv.geometry("900x400")
    pv.update()
    entry = pv.panel.zoom_entry
    assert pump(app.root, lambda: pv.winfo_height() == 400)
    assert entry.winfo_viewable()
    assert entry.winfo_rooty() + entry.winfo_height() <= pv.winfo_rooty() + pv.winfo_height()


def test_typed_zoom_is_limited(app):
    from snip_markup import MAX_VIEW_ZOOM

    pv = _preview(app, (300, 200))
    type_zoom(pv, "99999")
    assert pv.panel.view_scale == pytest.approx(MAX_VIEW_ZOOM)
    assert pv.panel.zoom_var.get() == "1600%"


def test_keys_in_the_zoom_box_do_not_reach_the_drawing(app):
    pv = _preview(app, (900, 500))
    pv.panel.set_tool("rect")
    drag_panel(pv.panel, (50, 50), (200, 150))
    pv.panel.set_tool("select")
    pv.panel.selected = 0
    entry = pv.panel.zoom_entry
    entry.focus_force()
    pv.update()
    entry.event_generate("<Delete>")
    pv.update()
    assert len(pv.drawing.shapes) == 1
    click(pv.panel, 5, 5)  # a click on the picture leaves the box
    assert str(pv.tk.call("focus")) != str(entry)


# --- opening pictures ---------------------------------------------------------------------------------


@pytest.mark.parametrize("ext", ["png", "jpg", "tif", "pdf"])
def test_open_picture_in_the_preview_at_its_own_size(app, tmp_path, ext):
    snip300.save_drawing(Drawing("image", Image.new("RGB", (400, 300), "red"), "original"), tmp_path / f"a.{ext}")
    pv = app.open_file(str(tmp_path / f"a.{ext}"))
    assert app.preview is pv and pv.drawing.background.size == (400, 300)
    assert pv.preset_var.get() == "original" and not pv.drawing.is_dirty
    pv.drawing.add(Rect(10, 10, 60, 60, Style()))
    assert pv.save_to(str(tmp_path / "b.png")) is True


def _two_pages(tmp_path):
    first, second = Image.new("RGB", (50, 40)), Image.new("RGB", (60, 30))
    first.save(tmp_path / "t.tif", save_all=True, append_images=[second])
    return str(tmp_path / "t.tif")


@pytest.mark.parametrize("answer, size", [(2, (60, 30)), (None, None)])
def test_open_asks_for_the_page(app, tmp_path, monkeypatch, answer, size):
    limits = []
    monkeypatch.setattr(snip300.simpledialog, "askinteger",
                        lambda *a, **k: limits.append((k["minvalue"], k["maxvalue"])) or answer)
    pv = app.open_file(_two_pages(tmp_path))
    assert limits == [(1, 2)]
    assert (pv.drawing.background.size if pv else None) == size


def test_open_bad_picture_shows_message_and_keeps_the_preview(app, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(snip300.messagebox, "showerror", lambda *a, **k: calls.append(a))
    (tmp_path / "x.pdf").write_bytes(b"broken")
    pv = _preview(app, (300, 200))
    app.preview = pv
    assert app.open_file(str(tmp_path / "x.pdf")) is None
    assert app.open_file(str(tmp_path / "missing.png")) is None
    assert len(calls) == 2 and app.preview is pv and pv.winfo_exists()


# --- Esc closes the preview --------------------------------------------------------------------------


def open_preview(app):
    app.root.withdraw()
    app._open_preview(Image.new("RGB", (400, 300), "white"))
    app.root.update()
    return app.preview


def test_escape_closes_the_preview_and_shows_the_main_window(app):
    key(open_preview(app), "<Escape>")
    assert app.preview is None and app.root.state() == "normal"


@pytest.mark.parametrize("answer, closed", [(None, False), (False, True)])
def test_escape_asks_when_there_are_unsaved_marks(app, monkeypatch, answer, closed):
    asked = []
    monkeypatch.setattr(snip300.messagebox, "askyesnocancel", lambda *a, **k: asked.append(1) or answer)
    pv = open_preview(app)
    pv.drawing.add(Rect(10, 10, 60, 60, Style()))
    key(pv, "<Escape>")
    assert asked == [1] and (app.preview is None) == closed


def test_first_escape_cancels_the_crop_and_the_second_closes(app):
    pv = open_preview(app)
    pv.panel.set_tool("crop")
    drag_panel(pv.panel, (60, 60), (200, 200))
    assert pv.panel.pending_crop is not None
    key(pv, "<Escape>")
    assert app.preview is pv and pv.panel.pending_crop is None
    key(pv, "<Escape>")
    assert app.preview is None


# --- Alt+S: full screen -----------------------------------------------------------------------------


class FakeHotkey:
    def __init__(self, active=True):
        import threading

        self.pressed = threading.Event()
        self.active = active


def test_hotkey_captures_full_screen_whatever_the_mode(app):
    app.set_mode("rect")
    app.delay_var.set(10)
    hotkey = FakeHotkey()
    app.start_hotkey(hotkey)
    assert "Alt+S" in app._hint_label.cget("text")
    hotkey.pressed.set()
    assert pump(app.root, lambda: app.preview is not None)
    assert app.preview.drawing.background.size == (640, 480)  # fake monitor
    assert app.overlay is None and not hotkey.pressed.is_set()


def test_unavailable_hotkey_is_not_advertised(app):
    app.start_hotkey(FakeHotkey(active=False))
    assert "Alt+S" not in app._hint_label.cget("text")


def test_second_press_while_waiting_does_not_start_another_capture(app):
    grabs = []
    grab = app.grab
    app.grab = lambda: grabs.append(1) or grab()
    app.capture_full_screen()
    app.capture_full_screen()
    app.new_capture()
    assert pump(app.root, lambda: app.preview is not None)
    assert len(grabs) == 1 and app.overlay is None


def test_print_screen_is_ignored_while_a_dialog_is_open(app, monkeypatch):
    monkeypatch.setattr(snip300, "window_enabled", lambda hwnd: False)
    app.capture_full_screen()
    assert app._capture_job is None and app.root.state() == "normal"


def test_theme_button_switches_open_windows_and_is_remembered(root, monkeypatch):
    import snip_theme

    monkeypatch.setattr(snip_theme, "_dark", False)
    if not snip_theme.set_theme(root, "dark"):
        pytest.skip("sv-ttk is not installed")
    app = snip300.App(root)
    drawing = app.open_drawing()
    app._open_preview(Image.new("RGB", (400, 300), "white"))
    root.update()
    for mode, outside in (("light", "#e6e6e6"), ("dark", "#2b2b2b")):
        app._theme_btn.invoke()
        root.update()
        assert snip_theme.load_mode() == mode and snip_theme.is_dark() is (mode == "dark")
        for window in (drawing, app.preview):
            assert window.panel.canvas.cget("background") == outside
            assert str(window._warning.cget("foreground")) == snip_theme.color("warn")
    app.preview.close()
    drawing.close()
