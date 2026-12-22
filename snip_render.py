"""Snip300 file renderer (cairo): PNG / TIFF / JPG and vector PDF.

All files come from one drawing code: PNG and PDF are drawn by the same `_draw_shapes`, TIFF and JPG are
saved from that image.
"""

from __future__ import annotations

import math
import os
from pathlib import Path

import cairo
from PIL import Image

from snip_core import save_image
from snip_drawing import (
    DRAWING_EXT,
    DRAWING_PATTERNS,
    Drawing,
    Ellipse,
    Geometry,
    Line,
    Pen,
    Rect,
    Text,
    arrow_head,
    export_geometry,
    pt_to_units,
)
from snip_i18n import t

FONT_FAMILY = "Arial"  # default font
LINE_SPACING = 1.2  # line spacing = 1.2 × text size
HIGHLIGHTER_ALPHA = 0.4  # highlighter opacity (design choice)
FULL_SCALE_LIMIT_PX = 4_000_000  # for a larger picture on screen only the visible part is scaled
STRIP_PX = 2048  # rows processed at a time when drawing a file
OUTSIDE_PAGE = (230, 230, 230)  # outside the page / picture on screen
_RASTER_EXTS = (".png", ".tif", ".tiff", ".jpg", ".jpeg")

_measure_surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1, 1)
_view_bg_cache: tuple | None = None  # (background object, width, height, scaled image): the last one used


def _scaled_background(bg: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Background scaled for the screen; not scaled again for the same image and size (speed while dragging)."""
    global _view_bg_cache
    if _view_bg_cache is not None and _view_bg_cache[0] is bg and _view_bg_cache[1:3] == size:
        return _view_bg_cache[3]
    rgb = bg.convert("RGB") if bg.mode != "RGB" else bg
    scaled = rgb if rgb.size == size else rgb.resize(size, Image.Resampling.LANCZOS)
    _view_bg_cache = (bg, *size, scaled)
    return scaled


def _rgb(color: str) -> tuple[float, float, float]:
    c = color.lstrip("#")
    return tuple(int(c[i : i + 2], 16) / 255 for i in (0, 2, 4))


def _set_font(ctx: cairo.Context, size: float, family: str = FONT_FAMILY) -> None:
    ctx.select_font_face(family, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)


def measure_text(text: str, size_pt: float, font: str = FONT_FAMILY) -> tuple[float, float]:
    """Box of a multi-line text in pt: (widest line, number of lines × 1.2 × size)."""
    ctx = cairo.Context(_measure_surface)
    _set_font(ctx, size_pt, font)
    lines = text.split("\n")
    width = max(ctx.text_extents(line).x_advance for line in lines)
    return width, LINE_SPACING * size_pt * len(lines)


def _apply_dash(ctx: cairo.Context, dash: str, width: float) -> None:
    """Line style: dashed (3w on, 2w off, flat ends), dotted (round dots 2w apart)."""
    if dash == "dashed":
        ctx.set_dash([3 * width, 2 * width])
        ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    elif dash == "dotted":
        ctx.set_dash([0, 2 * width])
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    else:
        ctx.set_dash([])


def _stroke_path(ctx: cairo.Context, shape) -> None:
    """Adds the shape's path to the context (does not draw it)."""
    if isinstance(shape, Pen):
        (x, y), *rest = shape.points
        ctx.move_to(x, y)
        for x, y in rest or [(x, y)]:
            ctx.line_to(x, y)
    elif isinstance(shape, Rect):
        ctx.rectangle(shape.x0, shape.y0, shape.x1 - shape.x0, shape.y1 - shape.y0)
    elif isinstance(shape, Ellipse):
        rx, ry = (shape.x1 - shape.x0) / 2, (shape.y1 - shape.y0) / 2
        ctx.save()
        ctx.translate(shape.x0 + rx, shape.y0 + ry)
        ctx.scale(max(rx, 1e-9), max(ry, 1e-9))
        ctx.new_sub_path()  # otherwise a line joins the arc to the point where the previous text ended
        ctx.arc(0, 0, 1, 0, 2 * math.pi)
        ctx.restore()  # so that the line width is not scaled


def _draw_shapes(ctx: cairo.Context, drawing: Drawing) -> None:
    """Draws the shapes in drawing units (scale and offset of the context must already be set)."""
    for shape in drawing.shapes:
        if isinstance(shape, Text):
            size = pt_to_units(drawing, shape.size_pt)
            ctx.set_source_rgb(*_rgb(shape.color))
            _set_font(ctx, size, shape.font)
            ascent = ctx.font_extents()[0]
            ctx.save()
            ctx.translate(shape.x, shape.y)
            ctx.rotate(math.radians(shape.angle))
            for i, line in enumerate(shape.text.split("\n")):
                ctx.move_to(0, ascent + i * LINE_SPACING * size)
                ctx.show_text(line)
            ctx.restore()
            continue
        width = pt_to_units(drawing, shape.style.width_pt)
        ctx.set_line_width(width)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        if isinstance(shape, Pen) and shape.highlighter:
            # single layer: the stroke is drawn in its own group, the group is painted once, translucent
            ctx.set_dash([])
            ctx.push_group()
            ctx.set_source_rgb(*_rgb(shape.style.color))
            _stroke_path(ctx, shape)
            ctx.stroke()
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(HIGHLIGHTER_ALPHA)
            continue
        ctx.set_source_rgb(*_rgb(shape.style.color))
        _apply_dash(ctx, shape.style.dash, width)
        if isinstance(shape, Line):
            end = shape.p2
            if shape.arrow:
                tip, b1, b2 = arrow_head(shape.p1, shape.p2, width)
                end = ((b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2)  # the line ends at the base of the arrow head
                if shape.style.dash == "solid":
                    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
            ctx.move_to(*shape.p1)
            ctx.line_to(*end)
            ctx.stroke()
            if shape.arrow:
                ctx.set_dash([])  # the arrow head is always solid
                ctx.move_to(*tip)
                ctx.line_to(*b1)
                ctx.line_to(*b2)
                ctx.close_path()
                ctx.fill()
        else:
            _stroke_path(ctx, shape)
            if isinstance(shape, (Rect, Ellipse)) and shape.fill:  # the fill first, then the outline over it
                ctx.set_source_rgb(*_rgb(shape.fill))
                ctx.fill_preserve()
                ctx.set_source_rgb(*_rgb(shape.style.color))
            ctx.stroke()
        ctx.set_dash([])


def _background_for(drawing: Drawing, geom: Geometry) -> Image.Image:
    """RGB background at the output size: the scaled background on a snip, white on a blank page."""
    size = (geom.width_px, geom.height_px)
    if drawing.mode == "image":
        bg = drawing.background.convert("RGB")
        return bg if bg.size == size else bg.resize(size, Image.Resampling.LANCZOS)
    return Image.new("RGB", size, "white")


def _shapes_layer(drawing: Drawing, size: tuple[int, int], scale: float, origin) -> Image.Image:
    """Draws the shapes on a transparent layer (RGBA)."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, *size)
    ctx = cairo.Context(surface)
    ctx.scale(scale, scale)
    ctx.translate(-origin[0], -origin[1])
    _draw_shapes(ctx, drawing)
    surface.flush()
    return Image.frombuffer("RGBA", size, bytes(surface.get_data()), "raw", "BGRa", surface.get_stride(), 1)


def render_view(drawing: Drawing, scale: float, size: tuple[int, int], origin=(0.0, 0.0),
                outside: tuple[int, int, int] = OUTSIDE_PAGE) -> Image.Image:
    """For the screen: draws an RGB image of `size`, turning drawing units into pixels with `scale`.

    The background on a snip, a white page on a blank page; the rest is `outside` (light gray by default, dark in
    the dark theme). Same `_draw_shapes` as for the files.
    """
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    base = Image.new("RGB", (w, h), outside)
    ox, oy = origin
    if drawing.mode == "image":
        bw, bh = drawing.background.size
        tw, th = max(1, round(bw * scale)), max(1, round(bh * scale))
        if tw * th <= FULL_SCALE_LIMIT_PX:  # scale the whole snip (cached, fast while dragging)
            base.paste(_scaled_background(drawing.background, (tw, th)), (round(-ox * scale), round(-oy * scale)))
        else:  # zoomed in a lot: cut and scale only the visible part
            left, top = max(0, math.floor(ox)), max(0, math.floor(oy))
            right, bottom = min(bw, math.ceil(ox + w / scale) + 1), min(bh, math.ceil(oy + h / scale) + 1)
            if right > left and bottom > top:
                part = drawing.background.crop((left, top, right, bottom)).convert("RGB")
                part = part.resize((max(1, round((right - left) * scale)), max(1, round((bottom - top) * scale))),
                                   Image.Resampling.LANCZOS)
                base.paste(part, (round((left - ox) * scale), round((top - oy) * scale)))
    else:
        page_w, page_h = drawing.page_size
        right = min(w, round((page_w - ox) * scale))
        bottom = h if page_h is None else min(h, round((page_h - oy) * scale))
        base.paste((255, 255, 255), (0, 0, max(0, right), max(0, bottom)))
    layer = _shapes_layer(drawing, (w, h), scale, origin)
    return Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")


def render_image(drawing: Drawing) -> Image.Image:
    """RGB image of the drawing at the output size."""
    geom = export_geometry(drawing, measure_text)
    out = _background_for(drawing, geom)
    # In strips: an A3 page at 1000 dpi is 193 million pixels; whole RGBA layers would need several GB of memory.
    ppu, (ox, oy) = geom.px_per_unit, geom.origin
    for top in range(0, geom.height_px, STRIP_PX):
        size = (geom.width_px, min(STRIP_PX, geom.height_px - top))
        layer = _shapes_layer(drawing, size, ppu, (ox, oy + top / ppu))
        if layer.getchannel("A").getbbox() is None:
            continue
        box = (0, top, size[0], top + size[1])
        strip = Image.alpha_composite(out.crop(box).convert("RGBA"), layer)
        out.paste(strip.convert("RGB"), box)
    return out


def _save_pdf(drawing: Drawing, geom: Geometry, path: str | os.PathLike) -> None:
    w_pt = geom.width_px / geom.dpi * 72
    h_pt = geom.height_px / geom.dpi * 72
    with open(path, "wb") as f:  # file object: also works for paths with non-ASCII characters
        surface = cairo.PDFSurface(f, w_pt, h_pt)
        ctx = cairo.Context(surface)
        if drawing.mode == "image":
            bg = _background_for(drawing, geom)
            data = bytearray(bg.convert("RGB").tobytes("raw", "BGRX"))
            stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_RGB24, bg.width)
            if stride != bg.width * 4:
                raise ValueError("Unexpected cairo stride")
            img_surface = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, bg.width, bg.height, stride)
            ctx.save()
            ctx.scale(72 / geom.dpi, 72 / geom.dpi)  # the image is in output pixels and embedded at 300 dpi
            ctx.set_source_surface(img_surface, 0, 0)
            ctx.paint()
            ctx.restore()
        scale = 72 / geom.dpi * geom.px_per_unit
        ctx.scale(scale, scale)
        ctx.translate(-geom.origin[0], -geom.origin[1])
        _draw_shapes(ctx, drawing)
        surface.finish()


def save_filetypes() -> list[tuple[str, str]]:
    """File types of the save dialogs; the editable drawing is written only when it is chosen here."""
    return [("PNG", "*.png"), ("TIFF", "*.tif *.tiff"), ("JPEG", "*.jpg *.jpeg"), ("PDF", "*.pdf"),
            (t("filetype.drawing"), DRAWING_PATTERNS)]


def save_drawing(drawing: Drawing, path: str | os.PathLike) -> None:
    """Saves PNG / TIFF / JPG (with dpi), vector PDF or an editable .snip300 drawing by extension.

    EmptyDrawingError for an empty drawing (before a file is created); ValueError for an unknown extension.
    """
    ext = Path(path).suffix.lower()
    if ext not in (".pdf", DRAWING_EXT) and ext not in _RASTER_EXTS:
        raise ValueError(t("err.bad_ext", ext=ext or t("err.no_ext")))
    geom = export_geometry(drawing, measure_text)  # stops here if empty; no file is opened
    if ext == ".pdf":
        _save_pdf(drawing, geom, path)
    elif ext == DRAWING_EXT:
        Path(path).write_text(drawing.to_json(), encoding="utf-8")
    else:
        save_image(render_image(drawing), path, dpi=geom.dpi)
