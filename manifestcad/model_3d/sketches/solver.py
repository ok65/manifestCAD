"""Solve a sketch in its plane. References are (geometry index, part) pairs."""
import math

import numpy as np
from scipy.linalg import null_space
from scipy.optimize import least_squares

from .constraints import SIDES, arc_centre


_CORNERS = {"bl": (-1, -1), "br": (1, -1), "tr": (1, 1), "tl": (-1, 1)}


class _Sketch:
    """Pack independent coordinates once and map picks to those coordinates."""

    def __init__(self, geometry, constraints):
        values = []
        referenced = {i for item in constraints for i, _ in item["refs"]}
        self.fields = {}
        self.fixed = {}
        self.bodies = {}
        self.squares = set()
        self.pick_axes = {}
        for i, entity in enumerate(geometry):
            if "source" in entity and i not in referenced:
                continue
            start = len(values)
            kind = entity["type"]
            if kind == "point" and "source" in entity:
                fields = ("point",)
            elif kind == "line":
                fields = ("start", "end")
            elif kind == "arc":
                fields = ("start", "mid", "end")
            elif kind == "circle":
                fields = ("centre", "radius")
                if "pick_axis" in entity:
                    self.pick_axes[i] = np.asarray(entity["pick_axis"], dtype=float)
            elif kind == "rectangle":
                fields = ("centre", "width", "height")
                if entity["width"] == entity["height"]:
                    self.squares.add(i)
                    fields = ("centre", "width")
            else:
                raise ValueError(f"Unsupported sketch geometry: {kind}")
            if "source" in entity:
                for key in fields:
                    self.fixed[i, key] = np.atleast_1d(np.asarray(entity[key], dtype=float))
                if kind == "line":
                    self.fixed[i, "mid"] = (self.fixed[i, "start"] + self.fixed[i, "end"]) / 2
                continue
            for key in fields:
                offset = len(values)
                if key in ("width", "height", "radius"):
                    values.append(entity[key])
                else:
                    values.extend(entity[key])
                self.fields[i, key] = slice(offset, len(values))
            self.bodies[i, "body"] = slice(start, len(values))
        self.initial = np.asarray(values, dtype=float)

    def movable_points(self, x):
        points = {ref: x[span] for ref, span in self.fields.items()}
        for i, _ in self.bodies:
            if (i, "start") in points:
                if (i, "mid") not in points:
                    points[i, "mid"] = (points[i, "start"] + points[i, "end"]) / 2
                else:
                    centre = arc_centre(points[i, "start"], points[i, "mid"], points[i, "end"])
                    points[i, "centre"] = np.asarray(centre)
                    points[i, "radius"] = np.array([math.dist(centre, points[i, "start"])])
            elif (i, "width") in points:
                width = points[i, "width"][0]
                height = points.get((i, "height"), [width])[0]
                for corner, (dx, dy) in _CORNERS.items():
                    points[i, corner] = points[i, "centre"] + np.array([dx*width, dy*height]) / 2
        for i, axis in self.pick_axes.items():
            offset = axis * points[i, "radius"][0]
            points[i, "pick_a"] = points[i, "centre"] - offset
            points[i, "pick_b"] = points[i, "centre"] + offset
        return points

    def points(self, x):
        return self.movable_points(x) | self.fixed

    def unpack(self, geometry, x):
        result = [entity.copy() for entity in geometry]
        for (i, key), span in self.fields.items():
            value = x[span]
            result[i][key] = float(value[0]) if len(value) == 1 else value.tolist()
        for i in self.squares:
            result[i]["height"] = result[i]["width"]
        return result


def _line(points, ref):
    i, part = ref
    if part != "body":
        raise ValueError("Expected a line")
    delta = points[i, "end"] - points[i, "start"]
    length = math.hypot(*delta)
    return delta / max(length, 1e-12), length


def _offset(point, origin, direction):
    x, y = point - origin
    return direction[0] * y - direction[1] * x


def _sharp_corners(points, refs):
    """Recover a rounded polygon's original corners by intersecting adjacent sides."""
    corners = []
    for previous, current in zip(refs[-1:] + refs[:-1], refs):
        a, _ = _line(points, previous)
        b, _ = _line(points, current)
        origin = points[previous[0], "end"]
        node = points[current[0], "start"]
        cross = a[0]*b[1] - a[1]*b[0]
        if abs(cross) < 1e-10:
            raise ValueError("Adjacent polygon sides must meet at an angle.")
        corners.append(origin + a*(_offset(origin, node, b)/cross))
    return corners


def _residuals(points, constraints, original):
    errors = []
    for constraint in constraints:
        kind = constraint["type"]
        refs = constraint["refs"]
        first = tuple(refs[0])
        if kind == "radius":
            errors.append(points[first[0], "radius"][0] - constraint["value"])
            continue
        if kind == "fix":
            errors.extend(points[first] - constraint["point"])
            continue
        second = tuple(refs[1])
        if kind == "centre_snap":
            centre = sum(points[tuple(ref)] for ref in refs[:-1]) / (len(refs)-1)
            index, part = refs[-1]
            relation = constraint["kind"]
            if relation == "coincident":
                errors.extend(centre - points[index, part])
            elif relation == "on_circle":
                errors.append(math.dist(centre, points[index, "centre"]) - points[index, "radius"][0])
            else:
                a, b = SIDES.get(part, ("start", "end"))
                start, end = points[index, a], points[index, b]
                if relation == "midpoint":
                    errors.extend(centre - (start+end)/2)
                else:
                    errors.append(_offset(centre, start, (end-start)/max(math.dist(start, end), 1e-12)))
        elif kind == "regular":
            # Consecutive directed edges are rotations of the first edge.
            # Endpoint coincidence is an independent, removable constraint.
            angle = math.tau / len(refs)
            if constraint.get("trimmed"):
                corners = _sharp_corners(points, refs)
                edges = [v-u for u, v in zip(corners, corners[1:]+corners[:1])]
            else:
                edges = [points[idx, "end"] - points[idx, "start"] for idx, _ in refs]
            dx, dy = edges[0]
            for step, edge in enumerate(edges[1:], 1):
                c, s = math.cos(step*angle), math.sin(step*angle)
                errors.extend((edge[0] - (c*dx-s*dy), edge[1] - (s*dx+c*dy)))
        elif kind == "tangent":
            direction, _ = _line(points, first)
            errors.append(direction @ (points[second] - points[second[0], "centre"]))
        elif kind == "coincident":
            errors.extend(points[first] - points[second])
        elif kind == "on_circle":
            errors.append(math.dist(points[first], points[second[0], "centre"]) - points[second[0], "radius"][0])
        elif kind == "distance":
            errors.append(math.dist(points[first], points[second]) - constraint["value"])
        elif kind in ("horizontal", "vertical"):
            axis = 1 if kind == "horizontal" else 0
            errors.append(points[first][axis] - points[second][axis])
        elif kind in ("midpoint", "on_line") and second[1] in SIDES:
            i, side = second
            a, b = SIDES[side]
            delta = points[first] - (points[i, a] + points[i, b]) / 2
            if kind == "midpoint":
                errors.extend(delta)
            else:
                # Rectangles are axis aligned; a point on the edge can slide along it.
                axis = 1 if side in ("bottom", "top") else 0
                errors.append(delta[axis])
        elif kind == "midpoint":
            errors.extend(points[first] - points[second[0], "mid"])
        elif kind in ("on_line", "point_distance"):
            direction, _ = _line(points, second)
            offset = _offset(points[first], points[second[0], "start"], direction)
            errors.append(offset if kind == "on_line" else abs(offset) - constraint["value"])
        elif kind in ("parallel", "perpendicular", "collinear", "equal", "line_distance"):
            a, length_a = _line(points, first)
            b, length_b = _line(points, second)
            if kind == "equal":
                errors.append(length_a - length_b)
                continue
            # Choose the nearer orientation once so a 90 degree initial error
            # doesn't switch branches during numerical differentiation.
            start_a, size_a = _line(original, first)
            start_b, size_b = _line(original, second)
            if kind == "perpendicular":
                b = np.array([-b[1], b[0]])
                start_b = np.array([-start_b[1], start_b[0]])
            if start_a @ start_b < 0:
                b = -b
            angle = math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)
            errors.append(angle * min(size_a, size_b))
            if kind in ("collinear", "line_distance"):
                offset = _offset(points[first[0], "mid"], points[second[0], "mid"], b)
                if kind == "line_distance":
                    # Keep the sketch on its original side, even during a large drag.
                    initial = _offset(original[first[0], "mid"], original[second[0], "mid"], b)
                    offset -= math.copysign(constraint["value"], initial)
                errors.append(offset)
        else:
            raise ValueError(f"Unknown sketch constraint: {kind}")
    return np.asarray(errors)


def validate(geometry, constraints):
    """Check solved positions without moving geometry during regeneration."""
    sketch = _Sketch(geometry, constraints)
    points = sketch.points(sketch.initial)
    errors = _residuals(points, constraints, points)
    if not np.all(np.abs(errors) <= 1e-6):
        raise ValueError("Conflicting or unsatisfied sketch constraints")


def solve(geometry, constraints, drag=None):
    """Return the nearest solution, giving document relations priority over dragging."""
    sketch = _Sketch(geometry, constraints)
    initial = sketch.initial
    original = sketch.points(initial)
    if drag is not None:
        (i, part), target = drag
        if "source" in geometry[i]:
            raise ValueError("Model references cannot be dragged")
        if part == "body":
            if (i, "radius") in sketch.fields:
                part = "radius"
                target = math.dist(geometry[i]["centre"], target)
            elif (i, "centre") in sketch.fields:
                part = "centre"
            else:
                part = "mid"

    def objective(x, weight):
        points = sketch.points(x)
        # Three priorities: satisfy constraints, follow the pointer, then
        # minimise movement in all remaining degrees of freedom.
        terms = [_residuals(points, constraints, original), (x - initial) * weight * 1e-4]
        if drag is not None:
            terms.append((points[i, part] - target) * weight)
        return np.concatenate(terms)

    if not initial.size:
        validate(geometry, constraints)
        return sketch.unpack(geometry, initial)
    # A softer initial fit allows rotation along a curved path. Tighten the
    # relations afterwards so a blocked drag cannot displace a fixed node.
    solution = least_squares(objective, initial, method="lm", args=(1.0,), max_nfev=50)
    solution = least_squares(objective, solution.x, method="lm", args=(1e-5,), max_nfev=50)
    result = sketch.unpack(geometry, solution.x)
    for entity in result:
        if "source" in entity:
            continue
        if entity["type"] in ("line", "arc") and math.dist(entity["start"], entity["end"]) <= 1e-6:
            raise ValueError("Constraint would collapse a sketch edge")
        if any(entity.get(key, 1) <= 1e-6 for key in ("width", "height", "radius")):
            raise ValueError("Constraint would collapse a sketch shape")
    validate(result, constraints)
    return result


def mobility(geometry, constraints):
    """A pick is free if a motion satisfying the linearised relations moves it."""
    sketch = _Sketch(geometry, constraints)
    x = sketch.initial
    if not x.size:
        return set()
    if not constraints:
        return set(sketch.movable_points(x)) | set(sketch.bodies)
    points = sketch.points(x)
    columns = []
    for index in range(len(x)):
        step = np.zeros_like(x)
        step[index] = 1e-5
        forward = _residuals(sketch.points(x + step), constraints, points)
        backward = _residuals(sketch.points(x - step), constraints, points)
        columns.append((forward - backward) / (2 * step[index]))
    motions = null_space(np.column_stack(columns), rcond=1e-8)
    free = set()
    for motion in motions.T:
        for ref, span in sketch.bodies.items():
            if np.linalg.norm(motion[span]) > 1e-7:
                free.add(ref)
        # Arc centres and radii depend nonlinearly on the three stored picks.
        shifted = sketch.movable_points(x + motion*1e-5)
        for ref, point in shifted.items():
            if np.linalg.norm(point - points[ref]) > 1e-12:
                free.add(ref)
    return free
