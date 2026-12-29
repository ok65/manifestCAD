"""Driving dimensions in sketch coordinates with screen-sized arrows and text."""
from math import dist

from ...model_3d.sketches.constraints import dimension_point, points
from .. import theme

_TAGS = ("constraint", "dimension")


def _span(screen, geometry, refs):
    """Project the perpendicular foot on the infinite line, even beyond its ends."""
    (i, part), (j, other) = refs
    point = dimension_point(geometry[i], part)
    if other != "body":
        return screen(point), screen(points(geometry[j])[other]), None
    x, y = geometry[j]["start"]
    u, v = geometry[j]["end"]
    dx, dy = u-x, v-y
    t = ((point[0]-x)*dx + (point[1]-y)*dy) / (dx*dx + dy*dy)
    foot = x+t*dx, y+t*dy
    extension = None
    if t < 0 or t > 1:
        extension = screen((x, y) if t < 0 else (u, v))
    return screen(point), screen(foot), extension


def _linear(a, b, w, h):
    """Try both sides of the measured span before moving further away."""
    length = dist(a, b)
    dx, dy = ((b[0]-a[0])/length, (b[1]-a[1])/length) if length else (1, 0)
    nx, ny = -dy, dx
    if ny > 0 or (ny == 0 and nx < 0):
        nx, ny = -nx, -ny
    # Clear the measured edge even when the text is wider than it is tall.
    reach = (abs(dx)*w + abs(dy)*h)/2 + 17
    gap = max(38, (abs(nx)*w + abs(ny)*h)/2 + 12)
    for level in range(3):
        for offset in (gap+level*30, -gap-level*30):
            start = a[0]+nx*offset, a[1]+ny*offset
            end = b[0]+nx*offset, b[1]+ny*offset
            if length > 2*reach:
                yield start, end, ((start[0]+end[0])/2, (start[1]+end[1])/2)
            yield start, end, (end[0]+dx*reach, end[1]+dy*reach)
            yield start, end, (start[0]-dx*reach, start[1]-dy*reach)


def _radial(centre, radius, w):
    x, y = centre
    for dx, dy in ((.8, -.6), (-.8, -.6), (.8, .6), (-.8, .6)):
        rim = x + radius*dx, y + radius*dy
        yield centre, rim, (rim[0]+(w/2+22)*dx/.8, rim[1]+dy*26)


def draw(canvas, screen, geometry, item, hits, active=False):
    """Paint one relationship and return the click target of its size in mm."""
    radial = item["type"] == "radius"
    label = f"{'R ' if radial else ''}{item['value']:.8g} mm"
    colour = theme.ACTIVE if active else theme.MINT
    text = canvas.create_text(0, 0, text=label, font=("Segoe UI", -14, "bold"),
                              fill=theme.INK if active else colour, tags=_TAGS)
    x1, y1, x2, y2 = canvas.bbox(text)
    w, h = x2-x1+10, y2-y1+4
    if radial:
        entity = geometry[item["refs"][0][0]]
        x, y = points(entity)["centre"]
        centre = screen((x, y))
        if entity["type"] == "arc":
            rim = screen(entity["mid"])
            radius = dist(centre, rim)
            dx, dy = rim[0]-centre[0], rim[1]-centre[1]
            reach = (w/2+20)/max(radius, 1)
            candidates = [(centre, rim, (rim[0]+dx*reach, rim[1]+dy*reach))]
        else:
            radius = dist(centre, screen((x + entity["radius"], y)))
            candidates = _radial(centre, radius, w)
        a = centre[0]-radius, centre[1]-radius
        b = centre[0]+radius, centre[1]+radius
    else:
        a, b, extension = _span(screen, geometry, item["refs"])
        candidates = _linear(a, b, w, h)

    width, height = canvas.winfo_width(), canvas.winfo_height()
    if (max(a[0], b[0]) < 0 or min(a[0], b[0]) > width or
            max(a[1], b[1]) < 0 or min(a[1], b[1]) > height):
        canvas.delete(text)
        return 0, 0, 0, 0

    def penalty(candidate):
        x, y = candidate[2]
        left, top = x-w/2, y-h/2
        right, bottom = left+w, top+h
        overhang = max(0, 3-left, 3-top, right-width+3, bottom-height+3)
        clashes = sum(left < bx+bw+4 and right+4 > bx and top < by+bh+4 and bottom+4 > by
                      for bx, by, bw, bh, _ in hits)
        return overhang, clashes

    start, end, (cx, cy) = min(candidates, key=penalty)
    cx = max(w/2+3, min(cx, width-w/2-3))
    cy = max(h/2+3, min(cy, height-h/2-3))

    def stroke(*coords, **style):
        # Keep the arrow legible over both silver faces and empty charcoal space.
        canvas.create_line(*coords, width=3, fill=theme.INK, tags=_TAGS, **style)
        canvas.create_line(*coords, fill=colour, tags=_TAGS, **style)

    if radial:
        stroke(start, end, arrow="last", arrowshape=(10, 12, 4))
        stroke(end, (cx, cy))
    else:
        if extension:
            stroke(extension, b, dash=(4, 3))
        for node, tip in ((a, start), (b, end)):
            dx, dy = tip[0]-node[0], tip[1]-node[1]
            scale = 5 / dist(node, tip)
            stroke(node[0]+dx*scale, node[1]+dy*scale, tip[0]+dx*scale, tip[1]+dy*scale)
        length = dist(start, end)
        if length >= 30:
            stroke(start, end, arrow="both", arrowshape=(9, 11, 4))
        else:
            # Reverse the heads so even sub-pixel spans get two distinct tips.
            dx, dy = (1, 0) if not length else ((end[0]-start[0])/length, (end[1]-start[1])/length)
            stroke(start, end)
            for tip, sign in ((start, -1), (end, 1)):
                tail = tip[0]+sign*dx*17, tip[1]+sign*dy*17
                stroke(tail, tip, arrow="last", arrowshape=(9, 11, 4))
        if dist(start, (cx, cy)) + dist(end, (cx, cy)) > length+1:
            near = min((start, end), key=lambda p: dist(p, (cx, cy)))
            stroke(near, (cx, cy))
    left, top = cx-w/2, cy-h/2
    canvas.create_rectangle(left, top, left+w, top+h, fill=colour if active else theme.PANEL,
                            outline=theme.INK if active else theme.SELECTED, tags=_TAGS)
    canvas.coords(text, cx, cy)
    canvas.tag_raise(text)
    return left, top, w, h
