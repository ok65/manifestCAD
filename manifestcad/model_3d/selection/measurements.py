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
