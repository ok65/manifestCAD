"""Screen-sized sketch controls and annotations for the 3D viewport."""
from math import cos, dist, sin, tau


def _arrow(painter, tail, tip, colour, width, shape):
    length = dist(tail, tip)
    if not length:
        return
    dx, dy = (tip[0]-tail[0])/length, (tip[1]-tail[1])/length
    inset, depth, half = shape
    notch = tip[0]-dx*inset, tip[1]-dy*inset
    for offset in (half+width/2, -half-width/2):
        wing = tip[0]-dx*depth-dy*offset, tip[1]-dy*depth+dx*offset
        painter.fill([tip, wing, notch], colour)


def draw(items, painter):
    """Preserve paint order so handles, panels and labels cover their guides."""
    for item in items:
        style = item.options
        coords = item.coords
        if item.kind == "text":
            if style.get("text"):
                painter.text(*coords, style["text"], style["fill"], style["font"])
            continue

        points = list(zip(coords[::2], coords[1::2]))
        width = style.get("width", 1)
        if item.kind == "line":
            colour = style["fill"]
            painter.line(points, colour, width, style.get("dash"))
            arrow = style.get("arrow")
            if arrow in ("first", "both"):
                _arrow(painter, points[1], points[0], colour, width, style["arrowshape"])
            if arrow in ("last", "both"):
                _arrow(painter, points[-2], points[-1], colour, width, style["arrowshape"])
            continue

        if item.kind == "rectangle":
            x, y, u, v = coords
            points = [(x, y), (u, y), (u, v), (x, v)]
        elif item.kind == "oval":
            # All circular markers are at most 15 pixels across.
            x, y, u, v = coords
            cx, cy = (x+u)/2, (y+v)/2
            points = [(cx+(u-x)/2*cos(i*tau/24), cy+(v-y)/2*sin(i*tau/24)) for i in range(24)]
        if style.get("fill"):
            painter.fill(points, style["fill"])
        if style.get("outline"):
            painter.line([*points, points[0]], style["outline"], width, style.get("dash"))
