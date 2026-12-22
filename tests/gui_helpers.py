"""Shared helpers for GUI tests (sending Tk events reliably)."""


def _shown(widget):
    """Tk drops mouse events sent to a window that is not visible: let the window be drawn first."""
    target = getattr(widget, "canvas", widget)
    while not target.winfo_viewable():
        widget.update()


def drag(obj, start, end):
    """Press, drag and release on `obj.canvas`."""
    _shown(obj)
    c = obj.canvas
    c.event_generate("<ButtonPress-1>", x=start[0], y=start[1])
    c.event_generate("<B1-Motion>", x=end[0], y=end[1])
    c.event_generate("<ButtonRelease-1>", x=end[0], y=end[1])
    obj.update()


def click(obj, x, y):
    _shown(obj)
    obj.canvas.event_generate("<ButtonPress-1>", x=x, y=y)
    obj.canvas.event_generate("<ButtonRelease-1>", x=x, y=y)
    obj.update()


def key(widget, sequence):
    """Tk delivers keyboard events properly only to the focused window: give it the focus first."""
    widget.focus_force()
    widget.update()
    widget.event_generate(sequence)
    widget.update()


def type_zoom(win, text, end="<Return>"):
    """Types a value into the zoom box and ends with the given key."""
    entry = win.panel.zoom_entry
    for _ in range(100):  # another window on the desktop may take the focus for a moment
        entry.focus_force()
        win.update()
        if str(win.tk.call("focus")) == str(entry):
            break
    entry.delete(0, "end")
    entry.insert(0, text)
    entry.event_generate(end)
    win.update()
