"""Build closed profiles in local XY, then place them on the sketch plane."""
from itertools import combinations
from typing import Any

from build123d import Edge, Face, Plane, Wire

from ..results.sketch_profile import SketchProfile

TOLERANCE = 1e-6  # In document coordinates


def _point(value):
    x, y = value
    if type(x) not in (float, int) or type(y) not in (float, int):
        raise ValueError("Expected two numeric sketch coordinates")
    return (x, y, 0)


def _positive(value, name):
    if type(value) not in (int, float) or value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _curve(entity):
    kind = entity["type"]
    if kind == "line":
        return Edge.make_line(_point(entity["start"]), _point(entity["end"]))
    if kind == "arc":
        return Edge.make_three_point_arc(
            _point(entity["start"]), _point(entity["mid"]), _point(entity["end"])
        )
    if kind in ("rectangle", "circle"):
        local = Plane(origin=_point(entity["centre"]))
        if kind == "circle":
            return Wire.make_circle(_positive(entity["radius"], "Circle radius"), local)
        return Wire.make_rect(
            _positive(entity["width"], "Rectangle width"),
            _positive(entity["height"], "Rectangle height"),
            local,
        )
    raise ValueError(f"Unsupported sketch geometry: {kind}")


def _loops(entities):
    edges = []
    loops = []
    ids = set()
    for index, entity in enumerate(entities):
        if not isinstance(entity, dict):
            raise ValueError(f"Expected an object for sketch entity {index}")
        if "id" in entity:
            entity_id = entity["id"]
            if not isinstance(entity_id, str) or not entity_id.strip() or entity_id in ids:
                raise ValueError(f"Invalid or duplicate sketch entity ID: {entity_id!r}")
            ids.add(entity_id)
        try:
            if entity.get("constraint", "default") != "default":
                raise ValueError("Unsupported sketch entity constraint")
            curve = _curve(entity)
            if type(entity.get("construction", False)) is not bool:
                raise ValueError("Construction flag must be boolean")
            if entity.get("construction"):
                continue
            if isinstance(curve, Wire):
                loops.append(curve)
            else:
                edges.append(curve)
        except Exception as exc:
            raise ValueError(f"Sketch entity {entity.get('id', index)}: {exc}") from exc

    if edges:
        chains = Wire.combine(edges, tol=TOLERANCE)
        if sum(len(chain.edges()) for chain in chains) != len(edges):
            raise ValueError("Could not join all sketch edges")
        for chain in chains:
            if not chain.is_closed:
                raise ValueError(f"Open sketch near {chain.position_at(0)} or {chain.position_at(1)}")
            loops.append(chain)
    if not loops:
        raise ValueError("Sketch requires a closed non-construction profile")
    return loops


def _filled_faces(loops):
    # For disjoint boundaries a single point on a loop determines containment.
    # A centroid would misclassify concentric rings and concave shapes.
    for first, second in combinations(loops, 2):
        if first.distance_to(second) <= TOLERANCE:
            raise ValueError("Sketch loops intersect or touch")

    regions = [Face(loop) for loop in loops]
    if any(not face.is_valid or face.area <= 0 for face in regions):
        raise ValueError("Invalid or self-intersecting sketch loop")

    holes = [[] for _ in loops]
    depths = []
    for index, loop in enumerate(loops):
        point = loop.position_at(0)
        parents = [
            i for i, region in enumerate(regions)
            if i != index and region.is_inside(point, TOLERANCE)
        ]
        depths.append(len(parents))
        if len(parents) % 2:
            parent = min(parents, key=lambda i: regions[i].area)
            holes[parent].append(loop)

    for index, loop in enumerate(loops):
        if depths[index] % 2 == 0:
            face = Face(loop, holes[index]) if holes[index] else regions[index]
            if not face.is_valid or face.area <= 0:
                raise ValueError("Invalid filled sketch profile")
            yield face


def build_profile(parameters: dict[str, Any], plane: Plane) -> SketchProfile:
    if parameters.get("constraints", []) != []:
        raise ValueError("Sketch constraints are not supported yet")
    geometry = parameters["geometry"]
    if not isinstance(geometry, list):
        raise ValueError("Sketch geometry must be an array")
    if not geometry:
        return SketchProfile(plane, ())
    loops = _loops(geometry)
    faces = tuple(plane.from_local_coords(face) for face in _filled_faces(loops))
    return SketchProfile(plane, faces)
