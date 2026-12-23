"""Snip300 drawing model: shapes, hit testing, undo / redo, the .snip300 file format.

It does not depend on the screen or on cairo; the screen (snip_draw) and the file renderer (snip_render) read it.

Units: mm on a blank page (top left corner of the page is 0, 0); pixels of the source image on a snip.
Line width and text size are always printed sizes in pt.
"""

from __future__ import annotations

import base64
import io
import json
import math
import re
from dataclasses import dataclass, replace

from collections.abc import Callable

from PIL import Image

from snip_core import PRESETS

Point = tuple[float, float]

# Output sizes
BLANK_DPI = 1000  # bitmap drawing
IMAGE_DPI = 300  # image with marks on it
MARGIN_MM = 2.0  # space above and below the drawing on a blank page (design choice)
# Blank page (width, height) in mm. Height None: the page is open downwards, the output is cut to the drawing.
# A4 = 210 × 297, A3 = 297 × 420 (ISO 216): the whole page is saved.
PAGE_SIZES_MM: dict[str, tuple[float, float | None]] = {
    "single": (90.0, None),
    "full": (190.0, None),
    "a4p": (210.0, 297.0),
    "a4l": (297.0, 210.0),
    "a3p": (297.0, 420.0),
    "a3l": (420.0, 297.0),
}
_ROTATED_PRESET = {"a4p": "a4l", "a4l": "a4p", "a3p": "a3l", "a3l": "a3p"}

FORMAT_NAME = "snip300-drawing"
DRAWING_EXT = ".snip300"
DRAWING_PATTERNS = "*.snip300"  # Open dialog
# 1: first version; 2: line style, highlighter, font; 3: A4 / A3 page, text angle in 90° steps; 4: text at any angle;
# 5: fill for rectangles and ellipses
FORMAT_VERSION = 5
MAX_UNDO = 200  # limit of undo steps (design choice)
_PRESETS_BY_MODE = {"blank": tuple(PAGE_SIZES_MM), "image": ("single", "full", "original")}


DASHES = ("solid", "dashed", "dotted")
FONTS = ("Arial", "Times New Roman", "Courier New")  # fonts offered in the toolbar


@dataclass(frozen=True)
class Style:
    color: str = "#000000"
    width_pt: float = 1.0
    dash: str = "solid"  # DASHES


@dataclass(frozen=True)
class Pen:
    points: tuple[Point, ...]
    style: Style = Style()
    highlighter: bool = False  # highlighter: translucent, no line style


@dataclass(frozen=True)
class Line:
    p1: Point
    p2: Point
    style: Style = Style()
    arrow: bool = False


@dataclass(frozen=True)
class _Box:
    x0: float
    y0: float
    x1: float
    y1: float
    style: Style = Style()
    fill: str | None = None  # fill color (#rrggbb); None: not filled

    def __post_init__(self):
        if self.x0 > self.x1:
            x0, x1 = self.x1, self.x0
            object.__setattr__(self, "x0", x0)
            object.__setattr__(self, "x1", x1)
        if self.y0 > self.y1:
            y0, y1 = self.y1, self.y0
            object.__setattr__(self, "y0", y0)
            object.__setattr__(self, "y1", y1)


@dataclass(frozen=True)
class Rect(_Box):
    pass


@dataclass(frozen=True)
class Ellipse(_Box):
    pass


@dataclass(frozen=True)
class Text:
    x: float  # top left corner
    y: float
    text: str
    size_pt: float = 8.0
    color: str = "#000000"
    font: str = "Arial"  # FONTS
    angle: float = 0  # clockwise degrees [0, 360); (x, y) is the text's own top left corner


Shape = Pen | Line | Rect | Ellipse | Text


def moved(shape: Shape, dx: float, dy: float) -> Shape:
    """Copy of the shape moved by (dx, dy)."""
    if isinstance(shape, Pen):
        return replace(shape, points=tuple((x + dx, y + dy) for x, y in shape.points))
    if isinstance(shape, Line):
        return replace(shape, p1=(shape.p1[0] + dx, shape.p1[1] + dy), p2=(shape.p2[0] + dx, shape.p2[1] + dy))
    if isinstance(shape, _Box):
        return replace(shape, x0=shape.x0 + dx, y0=shape.y0 + dy, x1=shape.x1 + dx, y1=shape.y1 + dy)
    if isinstance(shape, Text):
        return replace(shape, x=shape.x + dx, y=shape.y + dy)
    raise TypeError(f"Unknown shape: {shape!r}")


def _cos_sin(angle: float) -> tuple[float, float]:
    """Cosine and sine of the angle; free of rounding error at right angles."""
    exact = {0: (1.0, 0.0), 90: (0.0, 1.0), 180: (-1.0, 0.0), 270: (0.0, -1.0)}.get(angle)
    return exact or (math.cos(math.radians(angle)), math.sin(math.radians(angle)))


def text_corners(shape: Text, w: float, h: float, pad: float = 0.0) -> tuple[Point, ...]:
    """Page corners of a text whose unrotated size is w × h: its top left, top right, bottom right, bottom left."""
    c, s = _cos_sin(shape.angle)
    local = ((-pad, -pad), (w + pad, -pad), (w + pad, h + pad), (-pad, h + pad))
    return tuple((shape.x + u * c - v * s, shape.y + u * s + v * c) for u, v in local)


def text_box(shape: Text, w: float, h: float) -> tuple[float, float, float, float]:
    """Page box (x0, y0, x1, y1) of a text whose unrotated size is w × h."""
    corners = text_corners(shape, w, h)
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    return min(xs), min(ys), max(xs), max(ys)


def turned_text(shape: Text, angle: float, w: float, h: float) -> Text:
    """Copy of the text turned to `angle` degrees (clockwise) with its center kept in place."""
    angle %= 360
    (ax, ay), _, (bx, by), _ = text_corners(shape, w, h)
    (cx, cy), _, (dx, dy), _ = text_corners(replace(shape, angle=angle), w, h)
    return replace(shape, x=shape.x + (ax + bx - cx - dx) / 2, y=shape.y + (ay + by - cy - dy) / 2, angle=angle)


def rotated(shape: Shape, page_height: float) -> Shape:
    """The shape turned 90° clockwise with the page: (x, y) → (page height − y, x)."""

    def turn(x: float, y: float) -> Point:
        return page_height - y, x

    if isinstance(shape, Pen):
        return replace(shape, points=tuple(turn(*p) for p in shape.points))
    if isinstance(shape, Line):
        return replace(shape, p1=turn(*shape.p1), p2=turn(*shape.p2))
    if isinstance(shape, _Box):
        (x0, y0), (x1, y1) = turn(shape.x0, shape.y0), turn(shape.x1, shape.y1)
        return replace(shape, x0=min(x0, x1), y0=min(y0, y1), x1=max(x0, x1), y1=max(y0, y1))
    if isinstance(shape, Text):
        x, y = turn(shape.x, shape.y)
        return replace(shape, x=x, y=y, angle=(shape.angle + 90) % 360)
    raise TypeError(f"Unknown shape: {shape!r}")


def straightened(p1: Point, p2: Point) -> Point:
    """End of the line while Shift is held: snapped to horizontal or vertical, whichever is closer."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    return (p2[0], p1[1]) if abs(dx) >= abs(dy) else (p1[0], p2[1])


def arrow_head(p1: Point, p2: Point, width_units: float) -> tuple[Point, ...]:
    """Arrow head triangle: (tip = p2, base corner, base corner).

    The head length is 5 × the line width, half the base is 0.4 times that (design choice).
    """
    length = 5 * width_units
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    norm = math.hypot(dx, dy)
    ux, uy = (dx / norm, dy / norm) if norm else (1.0, 0.0)
    bx, by = p2[0] - length * ux, p2[1] - length * uy
    half = 0.4 * length
    nx, ny = -uy, ux
    return (p2, (bx + half * nx, by + half * ny), (bx - half * nx, by - half * ny))


def _dist_to_segment(px: float, py: float, a: Point, b: Point) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    seg2 = dx * dx + dy * dy
    s = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
    return math.hypot(px - (ax + s * dx), py - (ay + s * dy))


def _in_triangle(x: float, y: float, corners: tuple[Point, ...]) -> bool:
    sides = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        sides.append((bx - ax) * (y - ay) - (by - ay) * (x - ax))
    return all(v >= 0 for v in sides) or all(v <= 0 for v in sides)


def inside(shape: Shape, x: float, y: float) -> bool:
    """Whether (x, y) is inside a closed shape (rectangle, ellipse); False for other shapes."""
    if isinstance(shape, Rect):
        return shape.x0 <= x <= shape.x1 and shape.y0 <= y <= shape.y1
    if isinstance(shape, Ellipse):
        rx, ry = (shape.x1 - shape.x0) / 2, (shape.y1 - shape.y0) / 2
        if rx <= 0 or ry <= 0:
            return False
        return math.hypot((x - shape.x0 - rx) / rx, (y - shape.y0 - ry) / ry) <= 1
    return False


def hit(shape: Shape, x: float, y: float, tol: float, text_size: tuple[float, float] | None = None,
        width: float = 0.0) -> bool:
    """Whether (x, y) is within `tol` of the shape's line (for a text: inside its box).

    `width`: line width in drawing units; every part of a thick line and of an arrow head belongs to the shape.
    """
    if isinstance(shape, Line) and shape.arrow and width:
        head = arrow_head(shape.p1, shape.p2, width)
        if _in_triangle(x, y, head) or any(_dist_to_segment(x, y, head[i], head[i - 1]) <= tol for i in range(3)):
            return True
    if not isinstance(shape, Text):
        tol += width / 2
    if isinstance(shape, Line):
        return _dist_to_segment(x, y, shape.p1, shape.p2) <= tol
    if isinstance(shape, Pen):
        pts = shape.points
        if len(pts) == 1:
            return math.hypot(x - pts[0][0], y - pts[0][1]) <= tol
        return any(_dist_to_segment(x, y, a, b) <= tol for a, b in zip(pts, pts[1:]))
    if isinstance(shape, Rect):
        c = ((shape.x0, shape.y0), (shape.x1, shape.y0), (shape.x1, shape.y1), (shape.x0, shape.y1))
        return any(_dist_to_segment(x, y, c[i], c[(i + 1) % 4]) <= tol for i in range(4))
    if isinstance(shape, Ellipse):
        cx, cy = (shape.x0 + shape.x1) / 2, (shape.y0 + shape.y1) / 2
        rx, ry = (shape.x1 - shape.x0) / 2, (shape.y1 - shape.y0) / 2
        if rx <= tol or ry <= tol:  # almost a line
            return shape.x0 - tol <= x <= shape.x1 + tol and shape.y0 - tol <= y <= shape.y1 + tol
        radial = math.hypot((x - cx) / rx, (y - cy) / ry)
        return abs(radial - 1) * min(rx, ry) <= tol
    if isinstance(shape, Text):
        if text_size is None:
            return False
        c, s = _cos_sin(shape.angle)
        dx, dy = x - shape.x, y - shape.y
        u, v = dx * c + dy * s, dy * c - dx * s  # in the text's own axes
        return -tol <= u <= text_size[0] + tol and -tol <= v <= text_size[1] + tol
    raise TypeError(f"Unknown shape: {shape!r}")


# --- .snip300 file format --------------------------------------------------------------------------


def _style_dict(style: Style) -> dict:
    return {"color": style.color, "width_pt": style.width_pt, "dash": style.dash}


def _shape_to_dict(shape: Shape) -> dict:
    if isinstance(shape, Pen):
        return {"type": "pen", "points": [list(p) for p in shape.points], "highlighter": shape.highlighter,
                **_style_dict(shape.style)}
    if isinstance(shape, Line):
        return {"type": "line", "p1": list(shape.p1), "p2": list(shape.p2), "arrow": shape.arrow,
                **_style_dict(shape.style)}
    if isinstance(shape, _Box):
        kind = "rect" if isinstance(shape, Rect) else "ellipse"
        return {"type": kind, "x0": shape.x0, "y0": shape.y0, "x1": shape.x1, "y1": shape.y1,
                "fill": shape.fill, **_style_dict(shape.style)}
    if isinstance(shape, Text):
        return {"type": "text", "x": shape.x, "y": shape.y, "text": shape.text, "size_pt": shape.size_pt,
                "color": shape.color, "font": shape.font, "angle": shape.angle}
    raise TypeError(f"Unknown shape: {shape!r}")


def _shape_from_dict(d: dict) -> Shape:
    kind = d["type"]
    if kind == "text":
        angle = float(d.get("angle", 0))  # no text angle before version 3
        if not 0 <= angle < 360:
            raise ValueError(f"Bad text angle: {angle!r}")
        return Text(float(d["x"]), float(d["y"]), str(d["text"]), float(d["size_pt"]), str(d["color"]),
                    str(d.get("font", "Arial")), angle)  # no font in version 1
    dash = str(d.get("dash", "solid"))
    if dash not in DASHES:
        raise ValueError(f"Unknown line style: {dash!r}")
    style = Style(str(d["color"]), float(d["width_pt"]), dash)
    if kind == "pen":
        return Pen(tuple((float(x), float(y)) for x, y in d["points"]), style, bool(d.get("highlighter", False)))
    if kind == "line":
        return Line((float(d["p1"][0]), float(d["p1"][1])), (float(d["p2"][0]), float(d["p2"][1])), style,
                    bool(d["arrow"]))
    if kind in ("rect", "ellipse"):
        cls = Rect if kind == "rect" else Ellipse
        fill = d.get("fill")  # no fill before version 5
        if fill is not None and not (isinstance(fill, str) and re.fullmatch("#[0-9a-fA-F]{6}", fill)):
            raise ValueError(f"Bad fill color: {fill!r}")
        return cls(float(d["x0"]), float(d["y0"]), float(d["x1"]), float(d["y1"]), style, fill)
    raise ValueError(f"Unknown shape type: {kind!r}")


class Drawing:
    """Drawing: mode, background, preset and shapes; every method that changes it leaves one undo step."""

    def __init__(self, mode: str, background: Image.Image | None = None, preset: str = "single"):
        if mode not in _PRESETS_BY_MODE:
            raise ValueError(f"Unknown mode: {mode!r}")
        if mode == "image" and background is None:
            raise ValueError("Image mode needs a background image")
        self.mode = mode
        self.background = background
        self.preset = preset
        self.shapes: tuple[Shape, ...] = ()
        # Undo / redo: (shapes, background, page); cropping changes the background too. The page is set only
        # in a rotation step; other steps leave the current page choice alone (None).
        self._undo: list[tuple[tuple[Shape, ...], Image.Image | None, str | None]] = []
        self._redo: list[tuple[tuple[Shape, ...], Image.Image | None, str | None]] = []
        self._saved: tuple[tuple[Shape, ...], Image.Image | None] = ((), background)

    # changes
    def _change(self, shapes, background: Image.Image | None = None, preset: str | None = None) -> None:
        self._undo.append((self.shapes, self.background, self.preset if preset else None))
        del self._undo[:-MAX_UNDO]
        self._redo.clear()
        self.shapes = tuple(shapes)
        if background is not None:
            self.background = background
        if preset:
            self.preset = preset

    @property
    def page_size(self) -> tuple[float, float | None]:
        """(width, height) of the blank page in mm; the height is None on open pages."""
        return PAGE_SIZES_MM[self.preset]

    @property
    def can_rotate(self) -> bool:
        """Only pages with a fixed height (A4, A3) can be rotated."""
        return self.mode == "blank" and self.preset in _ROTATED_PRESET

    def rotate_page(self) -> None:
        """Turns the page and the drawing on it 90° clockwise; one undo step."""
        if not self.can_rotate:
            raise ValueError("Only A4 and A3 pages can be rotated")
        height = self.page_size[1]
        self._change((rotated(s, height) for s in self.shapes), preset=_ROTATED_PRESET[self.preset])

    def add(self, shape: Shape) -> None:
        self._change(self.shapes + (shape,))

    def move(self, i: int, dx: float, dy: float) -> None:
        self.replace(i, moved(self.shapes[i], dx, dy))

    def delete(self, i: int) -> None:
        self._change(self.shapes[:i] + self.shapes[i + 1 :])

    def replace(self, i: int, shape: Shape) -> None:
        self._change(self.shapes[:i] + (shape,) + self.shapes[i + 1 :])

    def reorder(self, i: int, front: bool) -> int:
        """Moves the shape to the front or the back; returns its new index. No undo step if it is already there."""
        return self.reorder_many((i,), front)[0]

    def reorder_many(self, indices, front: bool) -> tuple[int, ...]:
        """Moves the shapes to the front or the back in one undo step, in their own order; returns the new indexes."""
        old = sorted(set(indices))
        picked = tuple(self.shapes[i] for i in old)
        rest = tuple(s for i, s in enumerate(self.shapes) if i not in old)
        start = len(rest) if front else 0
        new = list(range(start, start + len(old)))
        if new != old:
            self._change(rest + picked if front else picked + rest)
        return tuple(new)

    def replace_many(self, new: dict[int, Shape]) -> None:
        """Replaces the shapes at the given indexes in one undo step."""
        self._change(new.get(i, s) for i, s in enumerate(self.shapes))

    def delete_many(self, indices) -> None:
        """Deletes the shapes at the given indexes in one undo step (eraser, Delete key)."""
        drop = set(indices)
        if drop:
            self._change(s for i, s in enumerate(self.shapes) if i not in drop)

    def clear(self) -> None:
        """Deletes all shapes in one undo step (Clear all)."""
        if self.shapes:
            self._change(())

    def mark_saved(self) -> None:
        self._saved = (self.shapes, self.background)

    @property
    def is_dirty(self) -> bool:
        """Whether the shapes or the background (crop) changed since the last save (or since opening)."""
        return self.shapes != self._saved[0] or self.background is not self._saved[1]

    def undo(self) -> None:
        self._step(self._undo, self._redo)

    def redo(self) -> None:
        self._step(self._redo, self._undo)

    def _step(self, source: list, other: list) -> None:
        if not source:
            return
        shapes, background, preset = source.pop()
        other.append((self.shapes, self.background, self.preset if preset else None))
        self.shapes, self.background = shapes, background
        if preset:
            self.preset = preset

    def crop(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """On a snip: crops the background to the box and moves the shapes by the same amount; one undo step.

        The box is limited to the image; ValueError if it is smaller than 2 × 2 pixels or on a blank page.
        Shapes left outside are not deleted (they are cut off in the output).
        """
        if self.mode != "image":
            raise ValueError("Only a snip can be cropped")
        w, h = self.background.size
        left, right = sorted((round(x0), round(x1)))
        top, bottom = sorted((round(y0), round(y1)))
        left, top = max(0, left), max(0, top)
        right, bottom = min(w, right), min(h, bottom)
        if right - left < 2 or bottom - top < 2:
            raise ValueError("Crop area is too small")
        self._change((moved(s, -left, -top) for s in self.shapes), self.background.crop((left, top, right, bottom)))

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    # file format
    def to_json(self) -> str:
        background = None
        if self.background is not None:
            buf = io.BytesIO()
            self.background.convert("RGB").save(buf, "PNG")
            background = base64.b64encode(buf.getvalue()).decode("ascii")
        data = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "mode": self.mode,
            "preset": self.preset,
            "background_png": background,
            "shapes": [_shape_to_dict(s) for s in self.shapes],
        }
        return json.dumps(data, ensure_ascii=False, indent=1)

    @classmethod
    def from_json(cls, text: str) -> Drawing:
        """Drawing from `.snip300` text; ValueError for a broken or foreign file. The undo stack is empty."""
        try:
            data = json.loads(text)
            if (not isinstance(data, dict) or data.get("format") != FORMAT_NAME
                    or data.get("version") not in range(1, FORMAT_VERSION + 1)):
                raise ValueError("Not a Snip300 drawing")
            mode, preset = data["mode"], data["preset"]
            if mode not in _PRESETS_BY_MODE or preset not in _PRESETS_BY_MODE[mode]:
                raise ValueError("Bad mode or preset")
            background = None
            if data["background_png"] is not None:
                background = Image.open(io.BytesIO(base64.b64decode(data["background_png"]))).convert("RGB")
            drawing = cls(mode, background, preset)
            drawing.shapes = tuple(_shape_from_dict(d) for d in data["shapes"])
            drawing.mark_saved()
        except (KeyError, TypeError, IndexError, OSError) as exc:
            raise ValueError(f"Damaged drawing file: {exc}") from exc
        return drawing


# --- output geometry -------------------------------------------------------------------------------

MeasureText = Callable[[str, float], tuple[float, float]]  # (text, size pt) -> (width pt, height pt)


class EmptyDrawingError(ValueError):
    """There is no shape on the blank page; nothing to save."""


@dataclass(frozen=True)
class Geometry:
    width_px: int
    height_px: int
    dpi: int
    px_per_unit: float
    origin: Point  # position of the output's top left corner, in drawing units


def _image_px_per_unit(drawing: Drawing) -> float:
    """On a snip: output pixels / source pixels. Scaled to the chosen width (enlarging included)."""
    target = PRESETS[drawing.preset]
    return target / drawing.background.width if target else 1.0


def pt_to_units(drawing: Drawing, pt: float) -> float:
    """Printed size (pt) → drawing units. 72 pt = 1 inch = 25.4 mm."""
    if drawing.mode == "blank":
        return pt * 25.4 / 72
    return pt * IMAGE_DPI / 72 / _image_px_per_unit(drawing)


def _vertical_extent(drawing: Drawing, shape: Shape, measure_text: MeasureText) -> tuple[float, float]:
    """Highest and lowest point the shape covers in the output (with half the line width and the text box)."""
    if isinstance(shape, Text):
        w_pt, h_pt = measure_text(shape.text, shape.size_pt)
        _, top, _, bottom = text_box(shape, pt_to_units(drawing, w_pt), pt_to_units(drawing, h_pt))
        return top, bottom
    half = pt_to_units(drawing, shape.style.width_pt) / 2
    if isinstance(shape, Pen):
        ys = [y for _, y in shape.points]
    elif isinstance(shape, Line):
        ys = [shape.p1[1], shape.p2[1]]
        if shape.arrow:
            ys += [y for _, y in arrow_head(shape.p1, shape.p2, 2 * half)]
    else:
        ys = [shape.y0, shape.y1]
    return min(ys) - half, max(ys) + half


def export_geometry(drawing: Drawing, measure_text: MeasureText) -> Geometry:
    """Pixel size and dpi of the file to save, and the scale from drawing units to pixels."""
    if drawing.mode == "image":
        ppu = _image_px_per_unit(drawing)
        w, h = drawing.background.size
        return Geometry(round(w * ppu), round(h * ppu), IMAGE_DPI, ppu, (0.0, 0.0))
    if not drawing.shapes:
        raise EmptyDrawingError("The drawing is empty")
    ppu = BLANK_DPI / 25.4
    page_w, page_h = drawing.page_size
    if page_h is not None:  # A4 / A3: the whole page
        return Geometry(round(page_w * ppu), round(page_h * ppu), BLANK_DPI, ppu, (0.0, 0.0))
    extents = [_vertical_extent(drawing, s, measure_text) for s in drawing.shapes]
    top = min(e[0] for e in extents) - MARGIN_MM
    bottom = max(e[1] for e in extents) + MARGIN_MM
    width_px = round(page_w * ppu)
    return Geometry(width_px, max(1, round((bottom - top) * ppu)), BLANK_DPI, ppu, (0.0, top))
