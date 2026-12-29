"""Model-space picking and screen-size constraint controls for the active sketch."""
from math import dist

from ...model_3d.sketches.constraints import SIDES, points
from .. import theme
from . import dimension_overlay
from .world import outline

LABELS = {
    "centre_snap": "Centre snap",
    "regular": "Regular polygon", "tangent": "Tangent", "fillet": "Fillet radius",
    "line_distance": "Distance to model edge",
    "on_circle": "Point on circle",
    "radius": "Radius",
    "fix": "Fix point", "coincident": "Coincident", "distance": "Distance",
    "horizontal": "Horizontal", "vertical": "Vertical", "midpoint": "Midpoint",
    "on_line": "Point on line", "point_distance": "Distance to line",
    "parallel": "Parallel", "collinear": "Collinear",
    "perpendicular": "Perpendicular", "equal": "Equal length",
}
_ICONS = {
    "centre_snap": "⊙",
    "regular": "⬡", "tangent": "◯", "fillet": "R",
    "line_distance": "mm",
    "on_circle": "◉",
    "radius": "mm",
    "fix": "×", "coincident": "⊙", "distance": "mm", "horizontal": "H",
    "vertical": "V", "midpoint": "△", "on_line": "⊸", "point_distance": "mm",
    "collinear": "⋯", "perpendicular": "⊥", "equal": "=",
}


def _radius(screen, entity, nodes):
    x, y = entity["centre"]
    return dist(nodes["centre"], screen((x + entity["radius"], y)))


def _segment_distance(x, y, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length_sq = dx*dx + dy*dy
    if not length_sq:
        return dist((x, y), start)
    t = min(1, max(0, ((x-start[0])*dx + (y-start[1])*dy) / length_sq))
    return dist((x, y), (start[0]+t*dx, start[1]+t*dy))


def _screen_nodes(screen, entity):
    return {part: screen(point) for part, point in points(entity).items()}


def _handles(entity, nodes):
    # A projected edge's endpoints need their own vertex sources.
    if "source" in entity and entity["type"] == "line":
        return ()
    return ((part, point) for part, point in nodes.items() if part not in ("pick_a", "pick_b"))


def pick(geometry, point, pixel_size, *, external_only=False):
    """Use sketch coordinates with a zoom-independent handle and edge tolerance."""
    nearest_node = nearest_body = None
    # Compare first by distance, then by whether the pick belongs to the model.
    x, y = point
    node_limit, body_limit = (8*pixel_size, True), (6*pixel_size, True)
    for index, entity in enumerate(geometry):
        external = "source" in entity
        if external_only and not external:
            continue
        nodes = points(entity)
        for part, point in _handles(entity, nodes):
            score = dist((x, y), point), external
            if score <= node_limit:
                node_limit, nearest_node = score, (index, part)
        if entity["type"] == "point":
            continue
        if entity["type"] == "circle":
            distance = abs(dist((x, y), nodes["centre"]) - entity["radius"])
        else:
            path = outline(entity, nodes, pixel_size)
            distance = min(_segment_distance(x, y, a, b) for a, b in zip(path, path[1:]))
        if (distance, external) <= body_limit:
            body_limit, nearest_body = (distance, external), (index, "body")
    if (nearest_node and nearest_body and "source" in geometry[nearest_node[0]]
            and "source" not in geometry[nearest_body[0]] and body_limit < node_limit):
        return nearest_body
    return nearest_node or nearest_body


def draw(canvas, screen, geometry, constraints, free, selected, hovered, options, popup,
         *, show_external=True, pointed=None):
    """Return pixel hit rectangles in paint order, with the popup on top."""
    active = set(map(tuple, selected))
    if hovered is not None:
        active.update(map(tuple, constraints[hovered]["refs"]))

    def colour(ref):
        if ref in active or ref == pointed:
            return theme.ACTIVE
        if "source" in geometry[ref[0]]:
            return theme.MODEL
        return theme.FREE if ref in free else theme.TEXT

    anchors = {}
    # Paint model edges below the sketch, raising selected references above both.
    order = sorted(range(len(geometry)), key=lambda i: (
        (i, "body") in active or (i, "body") == pointed, "source" not in geometry[i]))
    for index in order:
        entity = geometry[index]
        external = "source" in entity
        nodes = _screen_nodes(screen, entity)
        if entity["type"] == "point":
            anchors[index, "point"] = nodes["point"]
            continue
        body = index, "body"
        visible = not external or show_external or body in active
        if visible:
            width = 3 if body in active or body == pointed else 2
            dash = None
            if external and body not in active and body != pointed:
                width, dash = 1, (5, 3)
            elif entity.get("construction"):
                dash = (9, 4, 2, 4)
            canvas.stroke(entity, colour(body), width, dash, tags="constraint")
        if entity["type"] == "circle":
            x, y = nodes["centre"]
            r = _radius(screen, entity, nodes)
            anchors[body] = x+r, y
            for part in ("pick_a", "pick_b"):
                if part in nodes:
                    anchors[index, part] = nodes[part]
        else:
            if entity["type"] == "arc":
                anchors[body] = nodes["mid"]
            else:
                a, b = (("bl", "br") if entity["type"] == "rectangle" else ("start", "end"))
                anchors[body] = tuple((u+v)/2 for u, v in zip(nodes[a], nodes[b]))
            if entity["type"] == "rectangle":
                for side, (a, b) in SIDES.items():
                    anchors[index, side] = tuple((u+v)/2 for u, v in zip(nodes[a], nodes[b]))
        for part, point in _handles(entity, nodes):
            anchors[index, part] = point

    # Draw handles last so a crossing edge cannot obscure a selected point.
    for ref, (x, y) in anchors.items():
        if ref[1] in ("body", "pick_a", "pick_b") or ref[1] in SIDES or ref in active:
            continue
        if "source" in geometry[ref[0]]:
            if show_external:
                canvas.create_rectangle(x-3, y-3, x+3, y+3, fill=colour(ref), outline=theme.INK,
                                        tags="constraint")
        else:
            canvas.create_oval(x-4, y-4, x+4, y+4, fill=colour(ref), outline=theme.INK,
                               tags="constraint")
    for ref in active:
        if ref[1] != "body":
            x, y = anchors[ref]
            canvas.create_oval(x-6, y-6, x+6, y+6, fill=theme.ACTIVE, outline=theme.INK,
                               width=2, tags="constraint")

    hits = []
    width, height = canvas.winfo_width(), canvas.winfo_height()

    def badge(x, y, w, h, action, highlight=False):
        kind = constraints[action]["type"] if isinstance(action, int) else action
        if kind == "construction":
            highlight = all(geometry[i].get("construction") for i, _ in selected)
        canvas.create_rectangle(x, y, x+w, y+h, fill=theme.ACTIVE if highlight else theme.PANEL,
                                outline=theme.INK if highlight else theme.BORDER, tags="constraint")
        ink = theme.INK if highlight else theme.MINT
        cx, cy = x+w/2, y+h/2
        if kind == "construction":
            canvas.create_line(cx-9, cy+6, cx+9, cy-6, fill=ink, width=2, dash=(5, 3), tags="constraint")
        elif kind in ("fillet", "tangent"):
            canvas.create_line(cx-8, cy+8, cx-8, cy+2, cx-7, cy-2, cx-4, cy-5,
                               cx, cy-6, cx+8, cy-6, fill=ink, width=2, tags="constraint")
        elif kind == "delete":
            ink = theme.ERROR
            for coords in ((-8, -5, 8, -5), (-3, -8, 3, -8), (-2, -2, -2, 5), (2, -2, 2, 5)):
                x1, y1, x2, y2 = coords
                canvas.create_line(cx+x1, cy+y1, cx+x2, cy+y2, fill=ink, width=2, tags="constraint")
            canvas.create_line(cx-6, cy-5, cx-5, cy+8, cx+5, cy+8, cx+6, cy-5,
                               fill=ink, width=2, tags="constraint")
        elif kind == "parallel":
            # Draw independent strokes so font metrics cannot close the gap.
            for dx in (-4, 4):
                canvas.create_line(cx+dx-2, cy+6, cx+dx+2, cy-6, width=2,
                                   fill=ink, tags="constraint")
        else:
            canvas.create_text(cx, cy, text=_ICONS[kind], font=("Segoe UI Symbol", -15, "bold"),
                               fill=ink, tags="constraint")
        hits.append((x, y, w, h, action))

    for index, constraint in enumerate(constraints):
        if "value" in constraint:
            rect = dimension_overlay.draw(canvas, screen, geometry, constraint, hits, index == hovered)
            if rect[2]:
                hits.append((*rect, index))
            continue
        w = 22
        ax, ay = anchors[tuple(constraint["refs"][0])]
        if not (0 <= ax < width and 0 <= ay < height):
            continue
        x = ax+10 if ax+w+12 <= width else ax-w-10
        y = ay-30 if ay >= 32 else ay+10
        # Stack relationships sharing a point without hiding existing controls.
        while any(x < bx+bw+2 and x+w+2 > bx and y < by+bh+2 and y+22 > by
                  for bx, by, bw, bh, _ in hits):
            y += 23
            if y+20 > height:
                x = x-w-3 if ax >= width/2 else x+w+3
                y = 2
        badge(x, y, w, 20, index, index == hovered)

    if popup and options:
        px, py = popup
        x = max(2, min(px+12, width-30*len(options)-2))
        y = py+16 if py+46 <= height else py-44
        for option in options:
            badge(x, y, 28, 28, option)
            x += 30
    return hits
