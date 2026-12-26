"""Measurements available for the geometry under the pointer or selected in the view."""
from __future__ import annotations

from .geometry_pick import GeometryPick


def inspect_options(
    hovered: GeometryPick | None, selected: tuple[GeometryPick, ...], units: str = "mm"
) -> dict[str, str]:
    """Map each applicable menu label to its formatted measurement."""
    target = hovered
    if target is None and len(selected) == 1:
        target = selected[0]

    options = {}
    if target is not None:
        shape = target.shape
        if target.kind == "face":
            options["Area"] = f"Area  {shape.area:.2f} {units}²"
            radius = shape.radius
            if radius is not None:
                options["Radius"] = f"Radius  {radius:.2f} {units}"
        elif target.kind == "edge":
            from build123d import GeomType

            options["Length"] = f"Length  {shape.length:.2f} {units}"
            if shape.geom_type == GeomType.CIRCLE:
                options["Radius"] = f"Radius  {shape.radius:.2f} {units}"

    # AIS can return separate wrappers for the same hovered and selected subshape.
    if hovered is not None:
        others = [pick for pick in selected if not hovered.shape.is_same(pick.shape)]
        if len(others) != 1:
            return options
        first, second = hovered, others[0]
    elif len(selected) == 2 and not selected[0].shape.is_same(selected[1].shape):
        first, second = selected
    else:
        return options

    distance = first.shape.distance_to(second.shape)
    options["Distance"] = f"Distance  {distance:.2f} {units}"
    if first.kind == second.kind == "face" and first.shape.is_planar and second.shape.is_planar:
        angle = first.shape.normal_at().get_angle(second.shape.normal_at())
        options["Angle"] = f"Angle  {min(angle, 180 - angle):.2f}°"
    return options
