"""Sketch references and the relationships available for each selection."""
import math

DIMENSIONS = {"distance", "point_distance", "line_distance", "radius"}
SIDES = {"bottom": ("bl", "br"), "top": ("tl", "tr"), "left": ("bl", "tl"), "right": ("br", "tr")}


def arc_centre(start, mid, end):
    """Circumcentre of the three stored picks, in sketch coordinates."""
    a, b = mid[0]-start[0], mid[1]-start[1]
    c, d = end[0]-start[0], end[1]-start[1]
    det = 2*(a*d - b*c)
    if abs(det) < 1e-14:
        raise ValueError("Arc points must not be collinear.")
    return (start[0] + (d*(a*a+b*b) - b*(c*c+d*d))/det,
            start[1] + (a*(c*c+d*d) - c*(a*a+b*b))/det)


def points(entity):
    kind = entity["type"]
    if kind == "point":
        return {"point": tuple(entity["point"])}
    if kind in ("line", "arc"):
        keys = ("start", "mid", "end") if kind == "arc" else ("start", "end")
        nodes = {key: tuple(entity[key]) for key in keys}
        if kind == "arc":
            nodes["centre"] = arc_centre(*nodes.values())
        return nodes
    nodes = {"centre": tuple(entity["centre"])}
    if kind == "circle" and "pick_axis" in entity:
        for key, sign in (("pick_a", -1), ("pick_b", 1)):
            nodes[key] = tuple(c + sign*entity["radius"]*d for c, d in zip(nodes["centre"], entity["pick_axis"]))
    if kind == "rectangle":
        x, y = nodes["centre"]
        w, h = entity["width"] / 2, entity["height"] / 2
        nodes.update(bl=(x-w, y-h), tl=(x-w, y+h), br=(x+w, y-h), tr=(x+w, y+h))
    return nodes


def choices(geometry, selection, existing=()):
    """Map button names to canonical operands, regardless of click order."""
    if len(selection) > 2 or not selection or all("source" in geometry[i] for i, _ in selection):
        return {}
    if len(selection) == 2 and any(part in SIDES for _, part in selection):
        node, edge = selection
        if node[1] in SIDES:
            node, edge = edge, node
        if (geometry[edge[0]]["type"] != "rectangle" or node[0] == edge[0]
                or node[1] not in points(geometry[node[0]])):
            return {}
        refs = [list(node), list(edge)]
        return {kind: refs for kind in ("midpoint", "on_line")
                if not any(c["type"] == kind and c["refs"] == refs for c in existing)}
    if len(selection) == 1:
        i, part = selection[0]
        if part == "body" and geometry[i]["type"] in ("circle", "arc"):
            if any(c["type"] == "radius" and c["refs"] == [[i, "body"]] for c in existing):
                return {}
            return {"radius": [[i, "body"]]}
    refs = []
    for index, part in selection:
        kind = geometry[index]["type"]
        if part == "body" and kind in ("circle", "rectangle"):
            part = "centre"
        if part == "body" and kind != "line":
            return {}
        refs.append([index, part])
    if len(refs) == 1:
        index, part = refs[0]
        if part != "body":
            return {"fix": refs}
        # A line pick uses the same relationship as selecting its two endpoints.
        refs = [[index, "start"], [index, "end"]]
        types = ["horizontal", "vertical", "distance"]
    else:
        first, second = refs
        if first == second:
            return {}
        if first[1] == second[1] == "body":
            types = ["parallel", "collinear", "perpendicular", "equal"]
            if any("source" in geometry[i] for i, _ in refs):
                types.append("line_distance")
        elif "body" in (first[1], second[1]):
            if first[1] == "body":
                refs.reverse()
            if first[0] == second[0]:
                return {}
            types = ["midpoint", "on_line", "point_distance"]
        else:
            types = ["distance", "horizontal", "vertical"]
            if first[0] != second[0]:
                types.insert(0, "coincident")
            elif geometry[first[0]]["type"] == "rectangle":
                types = ["distance"]
    # Once a direction or incidence is specified, hide mutually exclusive
    # alternatives as well as duplicates. The solver checks indirect conflicts.
    blocked = set()
    for item in existing:
        if item["refs"] not in (refs, refs[::-1]):
            continue
        kind = item["type"]
        blocked.add(kind)
        if kind == "coincident":
            return {}
        if kind == "distance":
            blocked.add("coincident")
        if kind in ("horizontal", "vertical"):
            blocked.update(("horizontal", "vertical", "coincident"))
        if kind in ("parallel", "collinear"):
            blocked.add("perpendicular")
        if kind == "collinear":
            blocked.update(("parallel", "line_distance"))
        if kind == "line_distance":
            blocked.update(("parallel", "collinear", "perpendicular"))
        if kind == "perpendicular":
            blocked.update(("parallel", "collinear", "line_distance"))
        if kind in ("midpoint", "on_line"):
            blocked.update(("on_line", "point_distance"))
        if kind == "point_distance":
            return {}
    options = {kind: refs for kind in types if kind not in blocked}
    # Only the offset needs the model edge last. Older symmetric relationships
    # may have been saved with the model edge first.
    if "line_distance" in options and "source" in geometry[refs[0][0]]:
        options["line_distance"] = refs[::-1]
    if len(selection) == 2:
        for i, part in selection:
            if part == "body" and geometry[i]["type"] == "circle" and selection[0][0] != selection[1][0]:
                j, node = next(ref for ref in selection if ref[0] != i)
                if node != "body" and not any(
                    c["type"] == "on_circle" and c["refs"] == [[j, node], [i, "body"]]
                    for c in existing
                ):
                    options["on_circle"] = [[j, node], [i, "body"]]
    return options


def dimension_point(entity, part):
    """Use the sketch line's midpoint for its perpendicular offset to a model edge."""
    if part == "body":
        return tuple((a+b)/2 for a, b in zip(entity["start"], entity["end"]))
    return points(entity)[part]


def measure(geometry, refs):
    if len(refs) == 1:
        entity = geometry[refs[0][0]]
        if entity["type"] == "arc":
            return math.dist(points(entity)["centre"], entity["start"])
        return entity["radius"]
    (i, part), (j, other) = refs
    point = dimension_point(geometry[i], part)
    if other != "body":
        return math.dist(point, points(geometry[j])[other])
    x, y = geometry[j]["start"]
    u, v = geometry[j]["end"]
    return abs((u-x)*(point[1]-y) - (v-y)*(point[0]-x)) / math.hypot(u-x, v-y)


def check_schema(geometry, constraints):
    if not isinstance(constraints, list):
        raise ValueError("Expected an array of sketch constraints")
    for item in constraints:
        try:
            refs = item["refs"]
            kind = item["type"]
            if not isinstance(refs, list) or not refs:
                raise ValueError
            for i, part in refs:
                if type(i) is not int or i < 0:
                    raise ValueError
                if part != "body" and part not in SIDES and part not in points(geometry[i]):
                    raise ValueError
            if kind == "centre_snap":
                # Store the centre of the line loop without adding a diagonal
                # that would split a profile or interfere with picking.
                corners, (j, target) = refs[:-1], refs[-1]
                if len(corners) < 3 or any(
                    part != "start" or geometry[i]["type"] != "line" or "source" in geometry[i]
                    for i, part in corners
                ):
                    raise ValueError
                relation = item["kind"]
                if relation == "coincident":
                    if target not in points(geometry[j]):
                        raise ValueError
                elif relation in ("on_line", "midpoint"):
                    if not ((target == "body" and geometry[j]["type"] == "line")
                            or (target in SIDES and geometry[j]["type"] == "rectangle")):
                        raise ValueError
                elif relation != "on_circle" or target != "body" or geometry[j]["type"] != "circle":
                    raise ValueError
                continue
            if kind == "regular":
                if (type(item.get("trimmed", False)) is not bool or len(refs) < 3
                        or len({i for i, _ in refs}) != len(refs)
                        or any(geometry[i]["type"] != "line" or "source" in geometry[i] or part != "body"
                               for i, part in refs)):
                    raise ValueError
                continue
            if kind == "tangent":
                (a, line), (b, endpoint) = refs
                if (geometry[a]["type"] != "line" or line != "body"
                        or geometry[b]["type"] != "arc" or endpoint not in ("start", "end")):
                    raise ValueError
                continue
            if choices(geometry, refs).get(kind) != refs:
                raise ValueError
            if kind == "fix":
                x, y = item["point"]
                if any(type(n) not in (int, float) or not math.isfinite(n) for n in (x, y)):
                    raise ValueError
            if kind in DIMENSIONS:
                value = item["value"]
                if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                    raise ValueError
        except (IndexError, TypeError, KeyError, ValueError) as exc:
            raise ValueError(f"Invalid sketch constraint: {item}") from exc


def model_sources(constraints):
    """Collect selectors in operand order before querying the solid."""
    if not isinstance(constraints, list):
        raise ValueError("Expected an array of sketch constraints")
    sources = []
    for item in constraints:
        if not isinstance(item, dict) or not isinstance(item.get("refs"), list):
            raise ValueError("Invalid sketch constraint")
        for ref in item["refs"]:
            if not isinstance(ref, list) or len(ref) != 2:
                raise ValueError("Invalid sketch constraint reference")
            if isinstance(ref[0], dict):
                sources.append(ref[0])
    return sources


def bind_constraints(geometry, constraints, projected):
    """Translate saved model selectors into transient indices after the sketch nodes."""
    from .projections import resolve_indices

    linked = iter(resolve_indices(model_sources(constraints), projected))
    result = []
    for item in constraints:
        refs = []
        for index, part in item["refs"]:
            if isinstance(index, dict):
                index = len(geometry) + next(linked)
            elif type(index) is not int or not 0 <= index < len(geometry):
                raise ValueError("Invalid sketch constraint index")
            refs.append([index, part])
        result.append({**item, "refs": refs})
    check_schema([*geometry, *projected], result)
    return result


def stored_constraints(geometry, constraints):
    """Keep feature selectors in JSON so appending a sketch entity cannot move a reference."""
    return [
        {**item, "refs": [[geometry[i].get("source", i), part] for i, part in item["refs"]]}
        for item in constraints
    ]


def snapped_constraints(existing, added, model_nodes=()):
    """Link actual nodes only. A circle sizing pick has no stored endpoint."""
    links = []
    targets = dict(model_nodes)
    for index, entity in enumerate([*existing, *added]):
        for part, point in points(entity).items():
            ref = [index, part]
            if index >= len(existing) and point in targets:
                links.append({"type": "coincident", "refs": [targets[point], ref]})
            targets.setdefault(point, ref)
    return links
