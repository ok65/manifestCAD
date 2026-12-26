"""Register pickable edges and corners for native subshape selection."""


def enable_picking(context, shape, solid):
    """Register the actual subshapes, omitting smooth joins and seam-only points."""
    from collections import Counter
    from build123d import Compound
    from OCP.AIS import AIS_Shape
    from OCP.BRep import BRep_Tool
    from OCP.GeomAbs import GeomAbs_C0
    from OCP.SelectMgr import SelectMgr_Selection, SelectMgr_TBU_Add, SelectMgr_TOU_None
    from OCP.StdPrs import StdPrs_ToolTriangulatedShape
    from OCP.StdSelect import StdSelect_BRepSelectionTool
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_VERTEX

    seams = {
        edge for face in solid.faces() for edge in face.edges()
        if BRep_Tool.IsClosed_s(edge.wrapped, face.wrapped)
    }
    edges = [
        edge for edge in solid.edges()
        if edge not in seams and BRep_Tool.MaxContinuity_s(edge.wrapped) == GeomAbs_C0
    ]
    # A closed rim has a start vertex at the seam, but no physical corner there.
    incidence = Counter(vertex for edge in edges for vertex in edge.vertices())
    corners = [vertex for vertex, count in incidence.items() if count > 1]
    drawer = shape.Attributes()
    deflection = StdPrs_ToolTriangulatedShape.GetDeflection_s(solid.wrapped, drawer)
    for kind, parts in ((TopAbs_EDGE, edges), (TopAbs_VERTEX, corners)):
        if not parts:
            continue
        mode = AIS_Shape.SelectionMode_s(kind)
        selection = SelectMgr_Selection(mode)
        StdSelect_BRepSelectionTool.Load_s(
            selection, shape, Compound(parts).wrapped, kind, deflection, drawer.DeviationAngle()
        )
        shape.AddSelection(selection, mode)
        # Index our filtered entities directly. A full rebuild would restore the seams.
        selection.UpdateStatus(SelectMgr_TOU_None)
        selection.UpdateBVHStatus(SelectMgr_TBU_Add)
        context.Activate(shape, mode)
