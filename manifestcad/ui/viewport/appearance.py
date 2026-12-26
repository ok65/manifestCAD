"""Viewport appearance for solids and their interaction states."""


def highlight_styles(context):
    from OCP.Aspect import Aspect_TOM_O_POINT
    from OCP.Graphic3d import Graphic3d_ZLayerId_Top
    from OCP.Prs3d import (
        Prs3d_PointAspect, Prs3d_TypeOfHighlight_LocalDynamic, Prs3d_TypeOfHighlight_LocalSelected,
    )
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB

    # OCCT puts local hover in the cube's Topmost layer by default. Draw it
    # over the part, before the cube and Benchy get their own depth buffer.
    context.HighlightStyle(Prs3d_TypeOfHighlight_LocalDynamic).SetZLayer(Graphic3d_ZLayerId_Top)

    for kind, rgb in (
        (Prs3d_TypeOfHighlight_LocalDynamic, (0.0, 0.68, 0.53)),
        (Prs3d_TypeOfHighlight_LocalSelected, (0.04, 0.3, 0.95)),
    ):
        style = context.HighlightStyle(kind)
        color = Quantity_Color(*rgb, Quantity_TOC_RGB)
        style.SetColor(color)
        style.SetDisplayMode(1)
        style.SetPointAspect(Prs3d_PointAspect(Aspect_TOM_O_POINT, color, 4.0))


def shaded_shape(solid):
    """Style the generated body and its sharp edges."""
    from OCP.AIS import AIS_Shape
    from OCP.Aspect import Aspect_TOL_SOLID
    from OCP.GeomAbs import GeomAbs_C0
    from OCP.Prs3d import Prs3d_LineAspect
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB

    shape = AIS_Shape(solid.wrapped)
    shape.SetColor(Quantity_Color(0.55, 0.61, 0.67, Quantity_TOC_RGB))
    edge_color = Quantity_Color(0.045, 0.06, 0.07, Quantity_TOC_RGB)
    shape.Attributes().SetFaceBoundaryAspect(Prs3d_LineAspect(edge_color, Aspect_TOL_SOLID, 1))
    shape.Attributes().SetFaceBoundaryDraw(True)
    # Outline sharp joins and leave smooth boundaries such as cylinder seams unmarked.
    shape.Attributes().SetFaceBoundaryUpperContinuity(GeomAbs_C0)
    return shape
