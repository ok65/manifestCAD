"""Read-only solid geometry in sketch coordinates, with rebuildable references."""
from hashlib import sha256
from math import dist

from .placement import TOLERANCE


def _vertex_keys(vertices):
    """Use relative positions rather than OCCT traversal order or absolute sizes."""
    ranks = []
    for values in zip(*vertices):
        axis = {}
        last = None
        rank = -1
        for value in sorted(values):
            if last is None or value - last > TOLERANCE:
                rank += 1
                last = value
            axis[value] = rank
        ranks.append(axis)
    return {vertex: tuple(axis[v] for axis, v in zip(ranks, vertex)) for vertex in vertices}


def project(solid, feature_id, plane):
    """Project vertices, straight edges and circles parallel to the sketch plane."""
    if solid is None:
        return []
    from build123d import GeomType

    vertices = [tuple(vertex.center()) for vertex in solid.vertices()]
    keys = _vertex_keys(vertices)
    edges = []
    for edge in solid.edges():
        ends = sorted(tuple(v.center()) for v in edge.vertices())
        edges.append((edge, ends))

    # A changed connectivity or vertex ordering can invalidate the meaning of
    # a rank. Retain a compact signature of the labelled graph with every pick.
    graph = sorted((edge.geom_type.name, [keys[v] for v in ends]) for edge, ends in edges)
    topology = sha256(repr((sorted(keys.values()), graph)).encode()).hexdigest()
    local = {v: tuple(plane.to_local_coords(v)) for v in vertices}
    nearest = {}

    def stamp(*coords):
        return tuple(round(n / TOLERANCE) for n in coords)

    def add(kind, selector, depth, location, entity):
        # Front and back silhouettes often coincide. Keep one screen target.
        location = (kind, location)
        if location in nearest and nearest[location][0] <= depth:
            return
        source = {"feature": feature_id, "kind": kind, "selector": selector, "topology": topology}
        nearest[location] = depth, {**entity, "source": source}

    for vertex in sorted(vertices):
        x, y, z = local[vertex]
        add("vertex", list(keys[vertex]), abs(z), stamp(x, y), {"type": "point", "point": [x, y]})
    for edge, ends in edges:
        selector = [list(keys[v]) for v in ends]
        if edge.geom_type == GeomType.LINE and len(ends) == 2:
            a, b = (local[v] for v in ends)
            start, end = list(a[:2]), list(b[:2])
            if dist(start, end) <= TOLERANCE:
                continue
            depth = 0 if a[2] * b[2] <= 0 else min(abs(a[2]), abs(b[2]))
            location = tuple(sorted((stamp(*start), stamp(*end))))
            add("line", selector, depth, location, {"type": "line", "start": start, "end": end})
        elif edge.geom_type == GeomType.CIRCLE and edge.is_closed:
            if edge.normal().cross(plane.z_dir).length <= TOLERANCE:
                x, y, z = plane.to_local_coords(edge.arc_center)
                add("circle", selector, abs(z), stamp(x, y, edge.radius),
                    {"type": "circle", "centre": [x, y], "radius": edge.radius})
    return [entity for _, entity in nearest.values()]


def resolve_indices(sources, projected):
    """Look up stored selections and reject missing or ambiguous references."""
    def key(source):
        return source["feature"], source["kind"], source["topology"], repr(source["selector"])

    lookup = {}
    for index, entity in enumerate(projected):
        ref = key(entity["source"])
        lookup[ref] = index if ref not in lookup else None
    result = []
    for source in sources:
        try:
            index = lookup[key(source)]
            if index is None or projected[index]["source"] != source:
                raise ValueError
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Referenced model geometry changed or no longer exists") from exc
        result.append(index)
    return result
