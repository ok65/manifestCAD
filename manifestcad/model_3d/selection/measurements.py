"""Measurements available for the geometry under the pointer or selected in the view."""
from __future__ import annotations

from .geometry_pick import GeometryPick


def inspect_options(
    hovered: GeometryPick | None, selected: tuple[GeometryPick, ...], units: str = "mm"
) -> dict[str, str]:
    """Measure the committed selection, falling back to hover when it is empty."""
    picks = selected
    if not picks and hovered is not None:
        picks = (hovered,)

    if len(picks) == 1:
        target = picks[0]
        shape = target.shape
        if target.kind == "face":
            return {"Area": f"Area  {shape.area:.2f} {units}²"}
        if target.kind == "edge":
            from build123d import GeomType

            options = {"Length": f"Length  {shape.length:.2f} {units}"}
            if shape.geom_type == GeomType.CIRCLE:
                options["Radius"] = f"Radius  {shape.radius:.2f} {units}"
            return options
        return {}

    if len(picks) != 2 or picks[0].shape.is_same(picks[1].shape):
        return {}

    first, second = picks
    if first.kind == second.kind == "face" and first.shape.is_planar and second.shape.is_planar:
        angle = first.shape.normal_at().get_angle(second.shape.normal_at())
        plane_angle = min(angle, 180 - angle)
        if plane_angle > 1e-6:
            return {"Angle": f"Angle  {plane_angle:.2f}°"}

    distance = first.shape.distance_to(second.shape)
    return {"Distance": f"Distance  {distance:.2f} {units}"}

def dimension_path(command, picks):
    """Return a measured curve, witness edges and the model-space label anchor."""
    from build123d import Edge, Vertex

    shape = picks[0].shape
    if command == "Area":
        # A face's centre of mass can lie in a hole or outside the trimmed region.
        _, anchor, _ = shape.distance_to_with_closest_points(Vertex(shape.center()))
        return None, shape.edges(), anchor
    if command == "Radius":
        curve = Edge.make_line(shape.arc_center, shape.position_at(0.5))
    elif command == "Length":
        curve = shape
    elif command == "Angle":
        return _plane_angle_path(shape, picks[1].shape)
    elif command == "Distance":
        distance, a, b = shape.distance_to_with_closest_points(picks[1].shape)
        if distance <= 1e-7:
            return None, (), a
        curve = Edge.make_line(a, b)
    else:
        raise ValueError(f"Unknown measurement: {command}")
    return curve, (), curve.position_at(0.5)


def _plane_angle_path(first, second):
    """Draw the smaller angle in a section perpendicular to the intersection line."""
    from build123d import Edge

    a, b = first.normal_at(), second.normal_at()
    if a.dot(b) < 0:
        b = -b
    axis = a.cross(b).normalized()
    u, v = axis.cross(a), axis.cross(b)
    # Find a point on both planes near the two face centres.
    p, q = first.center(), second.center()
    origin = p + axis * ((q - p).dot(axis) / 2)
    origin += u * ((q - origin).dot(b) / u.dot(b))
    if (p - origin).dot(u) + (q - origin).dot(v) < 0:
        u, v = -u, -v
    radius = 0.25 * min(first.bounding_box().diagonal, second.bounding_box().diagonal)
    start, end = origin + u * radius, origin + v * radius
    middle = origin + (u + v).normalized() * radius
    arc = Edge.make_three_point_arc(start, middle, end)
    return arc, (Edge.make_line(origin, start), Edge.make_line(origin, end)), middle
