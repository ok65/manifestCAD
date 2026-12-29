"""Screen-space inference for drawing in a face-on sketch plane."""
from dataclasses import dataclass
from math import dist

from .constraints import SIDES, points


@dataclass(frozen=True)
class Snap:
    kind: str
    ref: tuple[int, str]
    point: tuple[float, float]

    def target(self, geometry):
        """Keep the actual picked reference, even when several nodes overlap."""
        index, part = self.ref
        return [geometry[index].get("source", index), part]


def placement_links(geometry, index, entity, start, end, first, last):
    """Link a new shape to its picks and record any needed circle sizing axis."""
    rim_pick = None
    if entity["type"] == "line":
        parts = ("start", "end")
    elif entity["type"] == "rectangle":
        nodes = points(entity)
        parts = [min(nodes, key=lambda key: dist(nodes[key], pick)) for pick in (start, end)]
    else:
        # A circle has no stored corners. Preserve the picked construction
        # handles as offsets in radii, so they follow later size changes.
        centred = tuple(entity["centre"]) == start
        parts = ("centre" if centred else "pick_a", "pick_b")
        if centred and last and last.kind == "coincident":
            rim_pick = last
        if (not centred and first) or (last and not rim_pick):
            entity["pick_axis"] = [(v - c) / entity["radius"] for v, c in zip(end, entity["centre"])]
    links = []
    for hit, part in zip((first, last), parts):
        if not hit:
            continue
        target = hit.target(geometry)
        if hit is rim_pick:
            # A point on the rim need not lock the angle of a radius.
            links.append({"type": "on_circle", "refs": [target, [index, "body"]]})
        else:
            links.append({"type": hit.kind, "refs": [[index, part], target]})
    return links


class SnapIndex:
    """Cache projected picks until the camera or sketch changes."""

    def __init__(self, geometry, screen):
        self.geometry = geometry
        self.screen = screen
        self.nodes = []
        self.edges = []
        self.circles = []
        for i, entity in enumerate(geometry):
            kind = entity["type"]
            nodes = points(entity)
            # Solid endpoints are separate projections with vertex selectors.
            if "source" not in entity or kind != "line":
                for part, point in nodes.items():
                    if part in ("pick_a", "pick_b"):
                        continue
                    self.nodes.append((screen(point), Snap("coincident", (i, part), point)))
            if kind == "circle":
                centre = nodes["centre"]
                rim = (centre[0]+entity["radius"], centre[1])
                self.circles.append((i, centre, entity["radius"], screen(centre),
                                     dist(screen(centre), screen(rim))))
            if kind == "line":
                self._segment((i, "body"), nodes["start"], nodes["end"])
            elif kind == "rectangle":
                for side, (a, b) in SIDES.items():
                    self._segment((i, side), nodes[a], nodes[b])

    def _segment(self, ref, a, b):
        if a == b:
            return
        centre = tuple((u+v)/2 for u, v in zip(a, b))
        self.nodes.append((self.screen(centre), Snap("midpoint", ref, centre)))
        self.edges.append((ref, a, b, self.screen(a), self.screen(b)))

    def find(self, cursor, local, radius, *, exclude=None, anchor=None):
        """Discrete targets take precedence over the underlying edge or rim."""
        if radius <= 0:
            return None
        best = None
        limit = (radius, 3)
        for pixel, node in self.nodes:
            i, part = node.ref
            if i == exclude or node.point == anchor:
                continue
            priority = 0 if part == "point" else 2 if node.kind == "midpoint" else 1
            score = dist(pixel, cursor), priority
            if score < limit:
                best, limit = node, score
        if best is not None:
            return best

        x, y = cursor
        for ref, a, b, (x1, y1), (x2, y2) in self.edges:
            if ref[0] == exclude or not (min(x1, x2)-radius <= x <= max(x1, x2)+radius
                                        and min(y1, y2)-radius <= y <= max(y1, y2)+radius):
                continue
            dx, dy = b[0]-a[0], b[1]-a[1]
            t = ((local[0]-a[0])*dx + (local[1]-a[1])*dy) / (dx*dx + dy*dy)
            if 0 <= t <= 1:
                point = a[0]+t*dx, a[1]+t*dy
                distance = dist(self.screen(point), cursor)
                if distance <= radius and point != anchor:
                    best, radius = Snap("on_line", ref, point), distance
        for i, centre, size, pixel, r in self.circles:
            if i == exclude or abs(dist(cursor, pixel)-r) > radius+2:
                continue
            length = dist(local, centre)
            if length:
                point = tuple(c+(u-c)*size/length for c, u in zip(centre, local))
                distance = dist(self.screen(point), cursor)
                if distance <= radius and point != anchor:
                    best, radius = Snap("on_circle", (i, "body"), point), distance
        return best
