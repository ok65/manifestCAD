"""Trim two sketch segments to a common, tangent circular arc in local XY."""
from dataclasses import dataclass
from math import atan2, dist, isfinite, sin, tan


@dataclass(frozen=True)
class Corner:
    refs: tuple
    vertex: tuple
    directions: tuple
    half_angle: float
    limit: float


def corner(geometry, i, j):
    """Find the two shared ends and the radius at which one edge disappears."""
    if i == j or not (0 <= i < len(geometry) and 0 <= j < len(geometry)):
        return None
    a, b = geometry[i], geometry[j]
    if any(e["type"] != "line" or "source" in e or e.get("construction") for e in (a, b)):
        return None
    matches = [(first, second) for first in ("start", "end") for second in ("start", "end")
               if dist(a[first], b[second]) <= 1e-6]
    if len(matches) != 1:
        return None

    first, second = matches[0]
    vertex = tuple((x+y)/2 for x, y in zip(a[first], b[second]))
    ends = (a["end" if first == "start" else "start"],
            b["end" if second == "start" else "start"])
    lengths = [dist(vertex, end) for end in ends]
    if min(lengths) <= 1e-6:
        return None
    directions = tuple(tuple((p-v)/length for p, v in zip(end, vertex))
                       for end, length in zip(ends, lengths))
    (ax, ay), (bx, by) = directions
    cross = abs(ax*by - ay*bx)
    if cross < 1e-9:
        return None
    half = atan2(cross, ax*bx + ay*by) / 2
    return Corner(((i, first), (j, second)), vertex, directions, half, min(lengths)*tan(half))


def _square_sides(geometry, constraints, i, j):
    """Find untrimmed width/height witnesses only for a linked, axis-aligned box."""
    axes, neighbours = {}, {}
    for item in constraints:
        if item["type"] not in ("horizontal", "vertical", "coincident"):
            continue
        (a, p), (b, q) = item["refs"]
        if not all(type(k) is int and geometry[k]["type"] == "line" for k in (a, b)):
            continue
        if p not in ("start", "end") or q not in ("start", "end"):
            continue
        if item["type"] == "coincident":
            neighbours.setdefault(a, set()).add(b)
            neighbours.setdefault(b, set()).add(a)
        elif a == b:
            axes[a] = item["type"]
    if i not in axes or j not in axes or axes[i] == axes[j]:
        return {}
    for a in neighbours.get(i, set()) - {j}:
        for b in neighbours.get(j, set()) - {i}:
            if (a in neighbours.get(b, ()) and axes.get(a) == axes[j] and axes.get(b) == axes[i]):
                return {i: b, j: a, a: a, b: b}
    return {}


def fillet(geometry, constraints, i, j, radius):
    """Return one atomic edit, preserving line identity and all remote references."""
    joint = corner(geometry, i, j)
    if joint is None:
        raise ValueError("Select two non-collinear sketch lines with a shared endpoint.")
    if type(radius) not in (int, float) or not isfinite(radius) or radius <= 0:
        raise ValueError("Enter a positive fillet radius in mm.")
    setback = radius / tan(joint.half_angle)
    if (joint.limit - radius) / tan(joint.half_angle) <= 1e-6:
        raise ValueError(f"Choose a radius below {joint.limit:.6g} mm to leave both lines intact.")

    items = []
    refs = [list(ref) for ref in joint.refs]
    for item in constraints:
        operands = item["refs"]
        if item["type"] == "coincident" and operands in (refs, refs[::-1]):
            continue  # The arc will replace this single joint with two joins.
        if item["type"] == "regular" and any(index in (i, j) for index, _ in operands):
            indices = [index for index, _ in operands]
            if not any({a, b} == {i, j} and dist(geometry[a]["end"], geometry[b]["start"]) <= 1e-6
                       for a, b in zip(indices, indices[1:]+indices[:1])):
                raise ValueError("The chosen corner conflicts with the regular polygon constraint.")
            # Keep the theoretical uncut outline regular after trimming.
            item = {**item, "trimmed": True}
        if item["type"] == "equal":
            trimmed = sum(index in (i, j) for index, _ in operands)
            if trimmed == 1:
                # The uncut opposite edges still measure the original square.
                sides = _square_sides(geometry, constraints, i, j)
                if not all(type(k) is int and k in sides for k, _ in operands):
                    raise ValueError("Remove the equal-length constraint before trimming this line.")
                item = {**item, "refs": [[sides[k], part] for k, part in operands]}
                if item["refs"][0] == item["refs"][1]:
                    raise ValueError("Opposite sides cannot keep equal lengths after trimming one.")
        if any(ref in refs for ref in operands):
            if (item["type"] not in ("horizontal", "vertical")
                    or operands[0][0] != operands[1][0]):
                raise ValueError("Remove the constraint on the shared corner before filleting it.")
        items.append(item)

    result = list(geometry)
    arc = {"type": "arc"}
    for (index, part), direction, tip in zip(joint.refs, joint.directions, ("start", "end")):
        point = [v + setback*d for v, d in zip(joint.vertex, direction)]
        result[index] = {**geometry[index], part: point}
        arc[tip] = point.copy()
        items.append({"type": "coincident", "refs": [[index, part], [len(geometry), tip]]})
        items.append({"type": "tangent", "refs": [[index, "body"], [len(geometry), tip]]})

    # Halfway along the minor arc, the projection on the bisector is
    # r*(1/sin(half) - 1). This equivalent expression avoids cancellation.
    a, b = joint.directions
    scale = setback / (2*(1+sin(joint.half_angle)))
    arc["mid"] = [v + scale*(u+w) for v, u, w in zip(joint.vertex, a, b)]
    if dist(arc["start"], arc["end"]) <= 1e-6 or dist(arc["mid"], joint.vertex) <= 1e-6:
        raise ValueError("The fillet is too small for this sketch.")
    items.append({"type": "radius", "refs": [[len(geometry), "body"]], "value": radius})
    result.append(arc)
    return result, items
