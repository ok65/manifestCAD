"""Resolve the available viewport commands at press time."""
from functools import partial

from ...model_3d.selection.measurements import inspect_options
from ..selection.selection_state import SelectionState


def viewport_commands(frame, selection: SelectionState, tree, create_sketch, units: str,
                      *, profile_id=None, create_feature=None):
    """Target hover for direct actions and the current selection for measurements."""
    hovered, selected = selection.hovered, selection.selected
    target = hovered or (selected[0] if len(selected) == 1 else None)
    groups = {}
    camera = {}
    if target and target.kind == "face" and target.shape.is_planar:
        camera["Normal to"] = partial(frame.camera.normal_to, target.shape)
    camera["Fit"] = frame.fit
    camera["View"] = {name: partial(frame.set_view_mode, name.lower())
                      for name in ("Shaded", "Wireframe", "Partial", "Line")}
    camera["Isometric"] = frame.camera.isometric
    groups["Camera"] = camera

    # A selected face stays the sketch target even over a different part of the body.
    support = hovered if not selected else (selected[0] if len(selected) == 1 else None)
    if profile_id is not None:
        groups["Feature"] = {
            "Extrude": partial(create_feature, profile_id, "add"),
            "Cut": partial(create_feature, profile_id, "subtract") if frame.has_solid else None,
        }
    elif support and support.kind == "face" and support.shape.is_planar:
        groups["Sketch"] = {"Coincident": partial(create_sketch, support), "Offset": None}
    else:
        label = "Hide tree" if tree.winfo_manager() else "Show tree"
        groups["Tree"] = {label: tree.toggle}

    pick = {}
    if hovered is not None or selection.hovered_profile:
        pick["Pick"] = partial(frame.select_owner, frame.context.DetectedOwner())
    if selected or selection.selected_profile:
        pick["Clear"] = partial(frame.select_owner, None)
    if pick:
        groups["Select"] = pick

    options = inspect_options(hovered, selected, units)
    if options or frame.measurements.active:
        # The left fan runs bottom to top. Keep the main measurement straight left.
        commands = {"Clear": frame.measurements.clear} if frame.measurements.active else {}
        picks = selected or (hovered,)
        for name, value in reversed(options.items()):
            commands[name] = partial(frame.measurements.show, name, value, picks)
        groups["Measure"] = commands
    return groups
