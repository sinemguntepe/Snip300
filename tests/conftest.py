import pytest


@pytest.fixture(autouse=True)
def own_settings(tmp_path_factory, monkeypatch):
    """Tests must not read or change the user's light / dark mode choice."""
    monkeypatch.setenv("APPDATA", str(tmp_path_factory.mktemp("appdata")))


@pytest.fixture
def root():
    """A hidden Tk root; GUI tests are skipped if there is no screen (Linux without DISPLAY)."""
    import os
    import sys

    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        pytest.skip("no screen (run with xvfb-run)")
    import tkinter as tk

    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()
