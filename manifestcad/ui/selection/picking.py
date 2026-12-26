"""Register pickable edges and corners for native subshape selection."""
from ...model_3d import GeometryPick
from ...model_3d.selection.boundaries import pickable_boundaries
from .selection_state import SelectionState


def enable_picking(context, shape, solid):
    """Register the actual subshapes, omitting smooth joins and seam-only points."""
    from build123d import Compound
    from OCP.AIS import AIS_Shape
    from OCP.SelectMgr import SelectMgr_Selection, SelectMgr_TBU_Add, SelectMgr_TOU_None
    from OCP.StdPrs import StdPrs_ToolTriangulatedShape
    from OCP.StdSelect import StdSelect_BRepSelectionTool
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_VERTEX

    edges, corners = pickable_boundaries(solid)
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


def read_selection(context, solid_id: str | None) -> SelectionState:
    """Read AIS on demand so there is only one owner of the live selection."""
    from OCP.StdSelect import StdSelect_BRepOwner

    # Navigation widgets also have AIS owners, but they have no model subshape.
    hovered = None
    owner = context.DetectedOwner()
    if isinstance(owner, StdSelect_BRepOwner) and owner.HasShape():
        hovered = GeometryPick.from_native(solid_id, owner.Shape())

    selected = []
    context.InitSelected()
    while context.MoreSelected():
        selected.append(GeometryPick.from_native(solid_id, context.SelectedShape()))
        context.NextSelected()
    return SelectionState(hovered, tuple(selected))
