"""Native, camera-relative navigation widget for the lower left of the view."""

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
    cube.SetBoxColor(Quantity_Color(0.62, 0.73, 0.78, Quantity_TOC_RGB))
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
