"""Temporary cursor badges and model-sized sketch previews."""
import math

from .. import theme
from .constraint_overlay import LABELS


def draw_snap(canvas, screen, hit, geometry):
    """Use a distinct midpoint triangle and name the exact relation before placement."""
    x, y = screen(hit.point)
    for ink, width in ((theme.INK, 5), (theme.ACTIVE, 2)):
        style = dict(outline=ink, width=width, tags="snap")
        if hit.kind == "midpoint":
            canvas.create_polygon(x, y-8, x+8, y+6, x-8, y+6, fill="", **style)
        elif hit.kind == "coincident":
            canvas.create_rectangle(x-6, y-6, x+6, y+6, **style)
        else:
            canvas.create_oval(x-6, y-6, x+6, y+6, **style)
    label = LABELS[hit.kind]
    if "source" in geometry[hit.ref[0]]:
        label = f"Model · {label}"
    top = y-26 if y > 48 else y+38
    text = canvas.create_text(x, top, text=label, font=("Segoe UI", 9, "bold"),
                              fill=theme.ACTIVE, tags="snap")
    left, upper, right, lower = canvas.bbox(text)
    dx = max(4-left, min(0, canvas.winfo_width()-right-4))
    canvas.move(text, dx, 0)
    panel = canvas.create_rectangle(left+dx-4, upper-2, right+dx+4, lower+2,
                                    fill=theme.PANEL, outline="", tags="snap")
    canvas.tag_lower(panel, text)


def draw_badge(canvas, tool, x, y):
    left = x + 12 if x + 32 < canvas.winfo_width() else x - 28
    top = y + 12 if y + 32 < canvas.winfo_height() else y - 28
    for colour, width in ((theme.INK, 5), (theme.MINT, 2)):
        props = dict(width=width, tags="tool")
        box = left, top, left+15, top+15
        if tool == "line":
            canvas.create_line(left, top+15, left+15, top, fill=colour, **props)
        elif tool == "arc":
            canvas.create_line(left, top+15, left+1, top+9, left+5, top+4, left+10, top+1,
                               left+15, top, fill=colour, **props)
        elif tool == "polygon":
            canvas.create_polygon(left+4, top, left+11, top, left+15, top+8,
                                  left+11, top+15, left+4, top+15, left, top+8,
                                  outline=colour, fill="", **props)
        elif tool == "rectangle":
            canvas.create_rectangle(left-1, top+3, left+16, top+13, outline=colour, **props)
        elif tool == "square":
            canvas.create_rectangle(*box, outline=colour, **props)
        else:
            canvas.create_oval(*box, outline=colour, **props)


def draw_preview(canvas, tool, mode, project, anchor, end, entity):
    """Draw the same constrained geometry that will be persisted on release."""
    x, y = project(end)
    ax, ay = project(anchor)
    canvas.stroke(entity, theme.MINT, tags="preview")
    colour = theme.MINT
    if tool == "line":
        size = f"L {math.dist(anchor, end):.2f}"
    else:
        if tool == "circle":
            size = f"R {entity['radius']:.2f}"
        else:
            size = f"Side {entity['width']:.2f}"
        if tool == "circle" and mode == "corner":
            # Use the two projected picks directly so pixel rounding cannot shift a corner.
            cx, cy = (ax + x) / 2, (ay + y) / 2
            dx, dy = (x - ax) / 2, (y - ay) / 2
            # A quarter-turn of the half-diagonal gives the other two corners.
            canvas.create_line(ax, ay, cx-dy, cy+dx, x, y, cx+dy, cy-dx, ax, ay,
                               fill=theme.MODEL, dash=(4, 3), tags="preview")
        canvas.create_line(ax, ay, x, y, fill=theme.MODEL, dash=(4, 3), tags="preview")
    canvas.create_oval(ax-3, ay-3, ax+3, ay+3, fill=colour, outline=theme.INK, tags="preview")
    return size
