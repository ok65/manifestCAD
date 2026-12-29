"""Viewport appearance for solids and their interaction states."""
from ..theme import INK, MINT, MODEL, TEXT


def occt_color(hex_value):
    """Use the same sRGB colours as Tk, converting to OCCT's linear space."""
    from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB

    red, green, blue = bytes.fromhex(hex_value.removeprefix("#"))
    return Quantity_Color(red/255, green/255, blue/255, Quantity_TOC_sRGB)


def highlight_styles(context):
    from OCP.Aspect import Aspect_TOM_O_POINT
    from OCP.Graphic3d import Graphic3d_ZLayerId_Top
    from OCP.Prs3d import (
        Prs3d_PointAspect, Prs3d_TypeOfHighlight_LocalDynamic, Prs3d_TypeOfHighlight_LocalSelected,
    )

    # OCCT puts local hover in the cube's Topmost layer by default. Draw it
    # over the part, before the cube and Benchy get their own depth buffer.
    context.HighlightStyle(Prs3d_TypeOfHighlight_LocalDynamic).SetZLayer(Graphic3d_ZLayerId_Top)

    for kind, tone in (
        (Prs3d_TypeOfHighlight_LocalDynamic, MODEL),
        (Prs3d_TypeOfHighlight_LocalSelected, MINT),
    ):
        style = context.HighlightStyle(kind)
        color = occt_color(tone)
        style.SetColor(color)
        style.SetDisplayMode(1)
        style.SetPointAspect(Prs3d_PointAspect(Aspect_TOM_O_POINT, color, 4.0))


def refine_curves(shape, pixel_size):
    """Bound the chord error of the display mesh in screen pixels."""
    from math import sqrt
    from OCP.Aspect import Aspect_TOD_ABSOLUTE
    from OCP.Precision import Precision

    drawer = shape.Attributes()
    # Keep finer meshes on zoom-out. Wait for a twofold change before remeshing.
    target = pixel_size * 0.25
    if drawer.HasOwnTypeOfDeflection() and drawer.MaximalChordialDeviation() <= target * 2:
        return False
    # The first display precedes Fit All. Bound it by part size, and avoid
    # unbounded tessellation when inspecting a tiny detail of a large part.
    span = sqrt(shape.BoundingBox().SquareExtent())
    tolerance = max(Precision.Confusion_s(), span * 1e-6, min(span / 5000, target))
    if drawer.HasOwnTypeOfDeflection() and drawer.MaximalChordialDeviation() <= tolerance:
        return False
    drawer.SetTypeOfDeflection(Aspect_TOD_ABSOLUTE)
    drawer.SetMaximalChordialDeviation(tolerance)
    drawer.SetDeviationAngle(0.12)
    return True


def overlay_shape(geometry):
    """Keep sketches, previews and dimensions out of the body's HLR projection."""
    from OCP.AIS import AIS_Shape
    from OCP.PrsMgr import PrsMgr_TOP_AllView

    shape = AIS_Shape(geometry.wrapped)
    shape.SetTypeOfPresentation(PrsMgr_TOP_AllView)
    return shape


def body_shape(solid):
    """Use the same selectable body for shaded, wire and hidden-line views."""
    from OCP.AIS import AIS_Shape
    from OCP.Aspect import Aspect_TOL_DOT, Aspect_TOL_SOLID
    from OCP.Prs3d import Prs3d_IsoAspect, Prs3d_LineAspect, Prs3d_TypeOfHLR

    shape = AIS_Shape(solid.wrapped)
    style_shaded(shape)
    drawer = shape.Attributes()
    wire = occt_color(TEXT)
    grey = occt_color("#909090")
    # Wireframe should trace the actual edges without a grid on curved faces.
    drawer.SetUIsoAspect(Prs3d_IsoAspect(wire, Aspect_TOL_SOLID, 1, 0))
    drawer.SetVIsoAspect(Prs3d_IsoAspect(wire, Aspect_TOL_SOLID, 1, 0))
    drawer.SetUnFreeBoundaryAspect(Prs3d_LineAspect(wire, Aspect_TOL_SOLID, 1.2))
    drawer.SetSeenLineAspect(Prs3d_LineAspect(wire, Aspect_TOL_SOLID, 1.5))
    drawer.SetHiddenLineAspect(Prs3d_LineAspect(grey, Aspect_TOL_DOT, 1.3))
    # Exact HLR preserves circular silhouettes and avoids triangulation seams.
    shape.SetTypeOfHLR(Prs3d_TypeOfHLR.Prs3d_TOH_Algo)
    return shape


def style_shaded(shape):
    """Style the generated body and its sharp edges."""
    from OCP.Aspect import Aspect_TOL_SOLID
    from OCP.GeomAbs import GeomAbs_C0
    from OCP.Prs3d import Prs3d_LineAspect

    shape.SetColor(occt_color("#cdcdcd"))
    edge_color = occt_color(INK)
    shape.Attributes().SetFaceBoundaryAspect(Prs3d_LineAspect(edge_color, Aspect_TOL_SOLID, 1))
    shape.Attributes().SetFaceBoundaryDraw(True)
    # Outline sharp joins and leave smooth boundaries such as cylinder seams unmarked.
    shape.Attributes().SetFaceBoundaryUpperContinuity(GeomAbs_C0)
