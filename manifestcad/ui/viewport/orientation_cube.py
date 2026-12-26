"""Native, camera-relative navigation widget for the lower left of the view."""
from pathlib import Path

CORNER_OFFSET = 82  # Centre in pixels from each window edge.


def create_orientation_cube():
    """Attach labels to the six world normals using ManifestCAD's Z-up convention."""
    from OCP.AIS import AIS_ViewCube
    from OCP.Aspect import Aspect_TOTP_LEFT_LOWER
    from OCP.Font import Font_FA_Bold
    from OCP.Graphic3d import Graphic3d_TMF_TriedronPers, Graphic3d_TransformPers, Graphic3d_Vec2i
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.TCollection import TCollection_AsciiString
    from OCP.V3d import V3d_Xneg, V3d_Xpos, V3d_Yneg, V3d_Ypos, V3d_Zneg, V3d_Zpos

    cube = AIS_ViewCube()
    cube.SetSize(76)
    cube.SetDrawAxes(False)
    cube.SetDrawEdges(False)
    cube.SetDrawVertices(False)
    cube.SetBoxFacetExtension(0)
    cube.SetBoxEdgeGap(0.7)
    cube.SetRoundRadius(0.055)
    cube.SetFont(TCollection_AsciiString("Segoe UI"))
    cube.SetFontHeight(16)
    cube.Attributes().TextAspect().Aspect().SetTextFontAspect(Font_FA_Bold)
    cube.SetBoxColor(Quantity_Color(0.14, 0.41, 0.50, Quantity_TOC_RGB))
    cube.SetBoxTransparency(0.8)
    cube.DynamicHilightAttributes().ShadingAspect().SetTransparency(0.7)
    cube.SetTextColor(Quantity_Color(0.012, 0.028, 0.034, Quantity_TOC_RGB))
    for side, label in (
        (V3d_Zpos, "TOP"), (V3d_Zneg, "BOT"),
        (V3d_Xneg, "LEFT"), (V3d_Xpos, "RIGHT"),
        (V3d_Yneg, "FRONT"), (V3d_Ypos, "BACK"),
    ):
        cube.SetBoxSideLabel(side, TCollection_AsciiString(label))

    # OCCT tracks the view rotation while keeping a constant size and corner offset.
    cube.SetTransformPersistence(Graphic3d_TransformPers(
        Graphic3d_TMF_TriedronPers, Aspect_TOTP_LEFT_LOWER, Graphic3d_Vec2i(CORNER_OFFSET, CORNER_OFFSET)
    ))
    return cube


def create_benchy(cube):
    """Centre the display-only 3DBenchy mesh in the cube's pixel coordinates."""
    from OCP.AIS import AIS_Triangulation
    from OCP.Graphic3d import Graphic3d_MaterialAspect, Graphic3d_NOM_PLASTER
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.RWStl import RWStl
    from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec

    mesh = RWStl.ReadFile_s(str(Path(__file__).with_name("assets") / "3DBenchy.stl"))
    mesh.ComputeNormals()
    # The 60 mm hull spans X from -29.175 to +30.825 and stands 48 mm tall.
    scale = 0.9 * cube.Size() / 60
    placement = gp_Trsf()
    placement.SetScale(gp_Pnt(), scale)
    placement.SetTranslationPart(gp_Vec(-0.825 * scale, 0, -24 * scale))

    boat = AIS_Triangulation(mesh)
    boat.SetLocalTransformation(placement)
    boat.Attributes().SetupOwnShadingAspect()
    shading = boat.Attributes().ShadingAspect()
    shading.SetMaterial(Graphic3d_MaterialAspect(Graphic3d_NOM_PLASTER))
    shading.SetColor(Quantity_Color(0.90, 0.23, 0.01, Quantity_TOC_RGB))
    boat.SetTransformPersistence(cube.TransformPersistence())
    boat.SetZLayer(cube.ZLayer())
    boat.SetInfiniteState(True)
    return boat
