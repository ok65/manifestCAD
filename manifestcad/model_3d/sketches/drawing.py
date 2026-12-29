"""Sketch drawing and snapping in local XY coordinates."""
from math import atan2, copysign, cos, dist, isfinite, sin, sqrt, tau

from .placement import TOLERANCE


def make_entity(tool: str, mode: str, start: tuple[float, float], end: tuple[float, float]) -> dict:
    """Build the geometry for a drag, including zero-size previews."""
    if tool == "line":
        return {"type": "line", "start": list(start), "end": list(end)}
    if tool not in ("circle", "square", "rectangle"):
        raise ValueError(f"Unsupported drawing tool: {tool}")
    if mode not in ("centred", "corner"):
        raise ValueError(f"Unsupported drawing mode: {mode}")

    x, y = start
    dx, dy = end[0] - x, end[1] - y
    if tool == "circle":
        if mode == "centred":
            return {"type": "circle", "centre": list(start), "radius": dist(start, end)}
        # The two picks form a square's diagonal, d = 2r√2, at any angle.
        centre = [x + dx / 2, y + dy / 2]
        return {"type": "circle", "centre": centre, "radius": dist(start, end) / (2 * sqrt(2))}

    if tool == "square":
        side = max(abs(dx), abs(dy))
        dx, dy = copysign(side, dx), copysign(side, dy)
    if mode == "corner":
        dx, dy = dx/2, dy/2
        x, y = x+dx, y+dy
    return {"type": "rectangle", "centre": [x, y], "width": 2*abs(dx), "height": 2*abs(dy)}


def centre_arc(centre, start, end):
    """Use the first radius and the counterclockwise sweep to the final pick."""
    radius = dist(centre, start)
    end_distance = dist(centre, end)
    if min(radius, end_distance) <= TOLERANCE or not all(map(isfinite, (radius, end_distance))):
        raise ValueError("Pick the start and end away from the arc centre.")
    x, y = centre
    angle = atan2(start[1]-y, start[0]-x)
    sweep = (atan2(end[1]-y, end[0]-x) - angle) % tau
    # Project the last pick onto the circle without losing an exact snapped end.
    finish = [c + (v-c)*(radius/end_distance) for c, v in zip(centre, end)]
    if dist(start, finish) <= TOLERANCE:
        raise ValueError("Pick a different end direction for the arc.")
    middle = [x + radius*cos(angle+sweep/2), y + radius*sin(angle+sweep/2)]
    return {"type": "arc", "start": list(start), "mid": middle, "end": finish}


def shape_lines(tool, mode, start, end, *, sides=6, base=0):
    """Return an editable line loop and its relations, indexed from base."""
    if tool == "polygon":
        if type(sides) is not int or sides < 3:
            raise ValueError("A polygon needs at least three sides.")
        x, y = start
        dx, dy = end[0]-x, end[1]-y
        vertices = [end]
        for i in range(1, sides):
            angle = tau*i/sides
            vertices.append((x + dx*cos(angle) - dy*sin(angle), y + dx*sin(angle) + dy*cos(angle)))
    elif tool in ("square", "rectangle"):
        box = make_entity(tool, mode, start, end)
        x, y = box["centre"]
        w = copysign(box["width"]/2, end[0]-start[0])
        h = copysign(box["height"]/2, end[1]-start[1])
        vertices = [(x-w, y-h), (x+w, y-h), (x+w, y+h), (x-w, y+h)]
    else:
        raise ValueError(f"Expected a closed shape, got {tool}.")

    edges, links = [], []
    for i, a in enumerate(vertices):
        following = (i+1) % len(vertices)
        b = vertices[following]
        length = dist(a, b)
        if not isfinite(length) or length <= TOLERANCE:
            raise ValueError("Each side needs a positive length.")
        edges.append(make_entity("line", "corner", a, b))
        links.append({"type": "coincident", "refs": [[base+i, "end"], [base+following, "start"]]})
        if tool != "polygon":
            links.append({"type": "vertical" if i % 2 else "horizontal",
                          "refs": [[base+i, "start"], [base+i, "end"]]})
    if tool == "square":
        links.append({"type": "equal", "refs": [[base, "body"], [base+1, "body"]]})
    if tool == "polygon":
        links.append({"type": "regular", "refs": [[base+i, "body"] for i in range(sides)]})
    return edges, links


def sketch_nodes(geometry) -> list[tuple[float, float]]:
    """Return unique snap points in drawing order, including construction geometry."""
    nodes = []
    for entity in geometry:
        kind = entity["type"]
        if kind in ("line", "arc"):
            nodes.append(tuple(entity["start"]))
            if kind == "arc":
                nodes.append(tuple(entity["mid"]))
            nodes.append(tuple(entity["end"]))
        elif kind in ("rectangle", "circle"):
            x, y = entity["centre"]
            nodes.append((x, y))
            if kind == "rectangle":
                half_width = entity["width"] / 2
                half_height = entity["height"] / 2
                for cx in (x - half_width, x + half_width):
                    for cy in (y - half_height, y + half_height):
                        nodes.append((cx, cy))
    return list(dict.fromkeys(nodes))
