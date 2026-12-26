"""Temporary cursor badges and model-sized sketch previews."""
import math


def draw_badge(canvas, tool, x, y):
    left = x + 12 if x + 32 < canvas.winfo_width() else x - 28
    top = y + 12 if y + 32 < canvas.winfo_height() else y - 28
    for colour, width in (("white", 5), ("#00675f", 2)):
        props = dict(width=width, tags="tool")
        box = left, top, left+15, top+15
        if tool == "line":
            canvas.create_line(left, top+15, left+15, top, fill=colour, **props)
        elif tool == "square":
            canvas.create_rectangle(*box, outline=colour, **props)
        else:
            canvas.create_oval(*box, outline=colour, **props)


def draw_preview(canvas, tool, mode, project, anchor, end, entity):
    """Draw the same constrained geometry that will be persisted on release."""
    x, y = project(end)
    ax, ay = project(anchor)
    colour = "#006e65"
    if tool == "line":
        canvas.create_line(ax, ay, x, y, fill=colour, width=2, tags="preview")
        size = f"L {math.dist(anchor, end):.2f}"
    else:
        if tool == "circle":
            size = f"R {entity['radius']:.2f}"
            half = entity["radius"]
        else:
            size = f"Side {entity['width']:.2f}"
            half = entity["width"] / 2
        if tool == "circle" and mode == "corner":
            # Use the two projected picks directly so pixel rounding cannot shift a corner.
            cx, cy = (ax + x) / 2, (ay + y) / 2
            dx, dy = (x - ax) / 2, (y - ay) / 2
            r = math.hypot(dx, dy) / math.sqrt(2)
            # A quarter-turn of the half-diagonal gives the other two corners.
            canvas.create_line(ax, ay, cx-dy, cy+dx, x, y, cx+dy, cy-dx, ax, ay,
                               fill="#164958", dash=(4, 3), tags="preview")
        else:
            cx, cy = project(entity["centre"])
            px, py = project((entity["centre"][0] + half, entity["centre"][1]))
            r = math.hypot(px - cx, py - cy)
        bounds = cx-r, cy-r, cx+r, cy+r
        if tool == "square":
            canvas.create_rectangle(*bounds, outline=colour, width=2, tags="preview")
        else:
            canvas.create_oval(*bounds, outline=colour, width=2, tags="preview")
        canvas.create_line(ax, ay, x, y, fill="#164958", dash=(4, 3), tags="preview")
    canvas.create_oval(ax-3, ay-3, ax+3, ay+3, fill=colour, outline="white", tags="preview")
    return size
