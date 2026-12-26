# ManifestCAD — parametric document prototype v0.1

The document is the authoritative model. A geometry generator consumes a snapshot and
returns backend-defined geometry. Neither the UI nor the viewport is required.

## Setup

Python 3.10+; core uses only the standard library. Run from the extracted project root.

    python -m pip install -e ".[geometry]"
    python -m unittest discover -s tests -v

The geometry extra pins build123d 0.10.0, tested with Python 3.12 in the cloud. Without
the extra, all core tests still run; integration tests skip.

## Package layout

- `manifestcad.parametric_model` owns the document, timeline and storage.
- `manifestcad.model_3d` builds geometry, describes picked subshapes and controls the camera.
- `manifestcad.ui` hosts the viewport and turns input into commands.

See the [package responsibilities and selection flow](PROJECT_PLAN.md#architecture).
Use these packages for imports. The former flat modules have been removed.
For example, import `Build123dGenerator` from `manifestcad.model_3d` and `TkViewport`
from `manifestcad.ui`. The existing public imports from `manifestcad` still work.

## Launch ManifestCAD on Windows

After setup, run the following from the repository root.

    python app.py

The default document is `examples/demo_part.json`, resolved relative to `app.py`.
To open your own document, pass its JSON path, for example `python app.py "my part.json"`.

| Gesture | Action |
| --- | --- |
| Hover | Highlight a face, edge or corner in teal |
| Left-click | Replace the selection with the highlighted feature |
| Ctrl + left-click | Add or remove a face, edge or vertex from the selection |
| Click empty space | Clear the selection |
| Left-drag | Orbit |
| Hold right button and drag | Enter a category, then release over an outer command |
| Drag back to the centre | Change category, or release in the centre to cancel |
| Escape | Close the open wheel or clear pinned measurements in the viewport |
| Shift + left-drag or middle-drag | Pan |
| Wheel up / down | Zoom in / out around the pointer |
| Left-click a face of the lower-left cube | Rotate to that view, keeping the zoom, camera target and part selection |
| F | Fit the part to the window |
| N | Look straight at the selected planar face, centred at the current zoom |
| T | Hide or show the operation tree without moving the camera |
| Double-click an active sketch | Enter drawing mode on its saved plane |
| Double-click another operation | Edit its name, enabled state and JSON parameters |
| F2 | Open the JSON editor for the active sketch or selected operation |
| F5 | Reload the open file and rebuild the model |

The radial menu remembers the geometry under the pointer when you press. Drag
right for **View**, left for **Measure**, down for **Select** and up for **Sketch**
or **Tree**. Only applicable directions appear. Releasing over an inner category
or outside the wheel cancels. Near a window edge the wheel shifts inward.

To measure the bracket, click the foot and Ctrl+click the upright. Hold the
right button anywhere in the viewport, drag left through **Measure** and
release on **Angle** to see 90°. Ctrl+click the upright again to remove it.
The same gesture now measures the foot's **Area**.

Measure uses the selection first and falls back to hover when nothing is selected.
Two parallel faces give the shortest distance between their surfaces. Two
nonparallel flat faces give the smaller angle between their planes. Other pairs
give minimum distance. Select one or two items to measure.

Dimensions stay attached to the model during orbit, pan and zoom. Distance arrows
join the closest points. Angles use an arc between the planes. Area outlines the
measured face. **Measure → Clear** or **Esc** removes all dimensions and keeps
your selection. A rebuild clears dimensions because the underlying geometry changes.

The translucent view cube contains a simplified [3DBenchy](https://www.3dbenchy.com/)
by Daniel Norée and Creative Tools. The boat follows the world axes and passes
clicks through to the cube. It is a display aid and stays out of exports.
See the [asset notes](manifestcad/ui/viewport/assets/3DBenchy.txt) for the source and licence.

**View → Normal to** targets the hovered flat face. Over empty space, a single
selection supplies the target. The camera keeps world Z upright and uses +Y
for top views and −Y for bottom views, matching the orientation cube.

A selected planar face takes priority for **Sketch**.
With no selection, the wheel uses the flat face under the pointer.

### Draw lines, circles and squares on a face

1. Click a flat face. Hold the right button, drag up through **Sketch**, then
   slightly left into **Coincident** and release. **Offset** is disabled.
   The app saves an empty sketch and fits the face squarely into view.
2. Right-drag through **Shapes**. Choose **Line** (upper right), **Circle** (right)
   or **Square** (lower right). Release on a tool to reuse it. To change the
   circle or square placement mode, continue outwards to a third ring. Each
   tool remembers its last choice independently for this session.
3. Click twice or press, drag and release. The tool stays active.
   - **Line** starts each segment at the last endpoint. Snap back to the first
     point to close a loop.
   - **Centred** (initial default) starts at the centre. Click the rim of a
     circle or a corner of a square.
   - **Corner to corner** for a circle uses the two picks as opposite corners
     of a rotating guide square. The circle sits halfway between them and touches
     all four sides. Snapping either corner uses the exact sketch node.
   - **Corner to corner** for a square keeps its sides aligned to the sketch
     axes. The larger horizontal or vertical change sets its side length.
4. **Escape** clears the tool and its unfinished preview. If the wheel is open,
   Escape closes it first. With no tool active, **Escape** or **Sketch → Finish**
   restores the previous camera.
   Double-click a sketch in the tree to resume.

The tool snaps to the nearest node in the current sketch. An orange marker
shows the target. Circle and rectangle centres, rectangle corners, line endpoints
and arc points are available. This copies the exact coordinates at placement.
Use the wheel to zoom or middle-drag to pan.

The desktop window shares one dictionary-backed `Config` from
`manifestcad/ui/config.py`. `settings["snap_distance_px"]` sets the capture
distance in screen pixels. Set it to zero to disable snapping. The separate
`drag_threshold_px` setting distinguishes drags from click jitter.

Unused sketches appear as blue outlines. Double-click a nested sketch to edit
the profile used by an extrusion. Standalone sketches save each segment, including open chains.
In a sketch that already drives an extrusion, click the first node to close and
save the outlined loop. Esc clears the unfinished loop. The app rebuilds the
active history before autosaving. An invalid edit leaves the last saved sketch intact.

Face alignment, sketch entry and exit, view cube turns and zoom ease into
position. Drag to orbit or pan to interrupt a move in model view. Wheel zoom
stays anchored at the pointer and counts every notch.

The upper-left tree floats over the model and shows the document's full history. Click the part name or
a chevron to fold a branch. Click a label to mark it in bold.
Scroll over the tree to browse long histories.

Try `python app.py examples/l_bracket.json` for an L bracket with four mounting
holes on each leg. Double-click a hole pattern to draw in it, or
select it and press **F2** to inspect its parameters.
**Save & rebuild** (Ctrl+Enter) regenerates the active history and writes to the
open JSON file. Use a copy to experiment. Escape cancels the edit.

A sketch appears under the first extrusion that uses its `parameters.profile` ID.
Disabled and rolled-back operations are dimmed and retain their sketch. Unused
sketches keep their place in the timeline. The tree derives these links from
the document each time it is populated.

Picking follows the visible sharp outlines. A click along a cylinder seam selects
the wall, and a click at the join on a circular rim selects the rim. Dragging
preserves the selection.

The Windows prototype embeds an OCCT view in a Tkinter frame using the frame's
native window handle. It needs Tk and a desktop with OpenGL. Run the desktop
check separately with `python -m unittest tests.viewport_smoke`.

### Using the selection

Read `viewport.selection.hovered` for a preview. Use `viewport.selection.selected`
for commands. It contains a tuple of all current picks.
Each pick exposes `kind`, `solid_id` and `shape`. For example, a UI tool can react to
a new selection without accessing the native viewer context.

```python
def on_selection(event):
    picks = event.widget.selection.selected
    if picks and picks[0].kind == "face":
        print(picks[0].solid_id, picks[0].shape.area)

viewport.bind("<<SelectionChanged>>", on_selection, add="+")
```

Selections belong to the displayed build. Rebuilding and displaying the result
clears them. **N** leaves the camera in place for curved faces, edges and vertices.

## Example

    from manifestcad.parametric_model import ParametricModel
    from manifestcad.model_3d import Build123dGenerator
    from build123d import export_step

    model = ParametricModel.load("examples/demo_part.json", generator=Build123dGenerator())
    model.update_operation_parameters("base", {"dimensions": [20, 10, 10]})
    shape = model.output_model()
    export_step(shape, "output.step")
    model.rollback()
    before_cut = model.output_model()
    model.rollforward()

Loading and editing the example changes that JSON file automatically.
To regenerate the original demo, remove or move the demo JSON first, then run
`python -m examples.create_part` (the create API never overwrites existing files).

## Document contract

- metadata: schema_version, immutable document ID, name, units, optional metadata.
- parameters: arbitrary JSON global variables. Their interpretation belongs to the backend.
- operations: an ordered list; each has immutable id, type, name, enabled and parameters.
  Sketches are operations, with their geometry and constraints stored in parameters.
- timeline.cursor: number of operations to include in a build, between 0 and list length.

The class deliberately does not validate operation-specific parameters, dependency references
or constraint semantics. Generators do that. IDs survive edits. References should point
backwards; a future operation schema/validator can enforce that rule.

## API

- `ParametricModel()`: create in memory; no disk writes until `save(path)`.
- `create(path)`, `load(path)`, `save(path=None)`, `reload()`: file binding and synchronisation.
- `document`, `metadata`, `parameters`, `operations`, `cursor`, `operation_count`, `path`: read-only snapshots.
- `add_operation(type, parameters, name=..., index=..., operation_id=...)`: returns immutable ID.
- `get_operation(id)`, `edit_operation(id, name=..., parameters=..., enabled=...)`:
  parameter dictionaries are replaced as a whole; use `update_operation_parameters` for shallow merge.
- `remove_operation(id)`: does not automatically delete dependent operations.
- `set_parameter`, `remove_parameter`, `update_metadata`: document updates.
- `seek(cursor)`, `rollback(steps=1)`, `rollforward(steps=1)`: timeline navigation.
  Rollback/rollforward clamp at the boundaries. New operations insert at the cursor by default,
  preserving later history. Removal adjusts cursor if the removed operation precedes it.
  This is feature history navigation, not undo/redo of edits.
- `active_document(cursor=...)`: detached prefix snapshot; retains suppressed operations.
- `output_model(cursor=..., generator=...)`: sends snapshot to backend, without modifying
  history or saving geometry. Backend skips disabled operations.

## Persistence

A bound model automatically saves every successful mutation, including timeline changes,
using a temporary file in the same directory and atomic publication. Failed writes leave the
in-memory document unchanged. External file changes are checked before mutations; reload()
adopts them explicitly. No file watcher, locking or concurrent-write guarantees (the check
and replacement are not a single atomic action). Single writer only. Initial creation uses
hard links for no-overwrite publication; the destination filesystem must support hard links.
The runtime source of truth is the private document; returned data is detached to prevent
untracked mutations. Geometry itself is never persisted in the JSON.

## Sketch-first geometry

Run `python -m examples.sketch_first` from the repository root. It builds a plate,
changes its width, rolls back to the sketch, restores the extrusion and reopens the
saved JSON. A single cut then drills six holes through the plate.

### Build output

The generator receives a detached document. Existing `generate(document)` and
`model.output_model()` calls return the native body or `None` when there is no body.
For sketch previews, use the richer build result:

    generator = Build123dGenerator()
    result = generator.build(model.active_document(cursor=1))
    for sketch_id, profile in result.profiles.items():
        print(sketch_id, sum(face.area for face in profile.faces))

- `solid` and `solid_id` give the current body and its last producing operation.
  Both are `None` before the first solid.
- `profiles` maps each enabled sketch ID to its plane and filled faces in world coordinates.
  Face order is incidental. Reference the sketch by operation ID.
- `reference_planes[(box_id, "face_top")]` is the original box-top plane.
  Regeneration recreates the native handles. Only design intent goes into JSON.
- Builds stop at the first invalid operation. `GeometryError` identifies its name, ID and cause.

### Sketch parameters

This sketch extrudes into a plate with two holes. The construction line crosses the
outline without dividing the plate.

```json
{
  "plane": {"type": "datum", "name": "XY"},
  "geometry": [
    {"id": "plate", "type": "rectangle", "centre": [0, 0], "width": 30, "height": 10},
    {"id": "left", "type": "circle", "centre": [-10, 0], "radius": 2},
    {"id": "right", "type": "circle", "centre": [10, 0], "radius": 2},
    {"id": "axis", "type": "line", "start": [-16, 0], "end": [16, 0], "construction": true}
  ],
  "constraints": []
}
```

Coordinates are local pairs in millimetres. XY, XZ and YZ start at the world origin
and face +Z, −Y and +X respectively. To reassign a sketch, update its `plane` parameter.
For example, `{"feature": "base", "entity": "face_top"}` uses an earlier enabled box's
original top plane, with the origin at its minimum X and Y and maximum Z.

Circles and axis-aligned rectangles are closed. Lines use `start` and `end`. Circular
arcs use `start`, `mid` (a point on the arc) and `end`. Line and arc endpoints join
in any order or direction with a tolerance of 0.000001 mm. Give entities unique
string IDs within a sketch and keep them when editing dimensions. Legacy entities
may omit IDs. Any entity can be marked `"construction": true`.

A coincident plane stores the earlier solid feature ID, origin, normal and local X
direction. Rebuilding checks for a planar face with that orientation and plane
position on the earlier result. Moving that plane requires reattaching the sketch.
A drawn circle stores its local `centre`, `radius` and `"constraint": "default"`.
The coordinates set its placement directly.

An empty sketch has `"geometry": []`. Extrusion requires a closed modelling loop.
The first boundary fills,
the next nested boundary leaves a hole, and the third creates an island.
Open chains are saved and displayed as edges. Extrusion requires every
non-construction path to close. Touching, crossing or self-intersecting
closed boundaries fail the build.
The document stores constraints. The generator rejects nonempty constraint lists
until sketch solving is available.

### Extrusion

Use `{"profile": "outline", "mode": "add", "depth": 5}` to extrude every filled
region of the earlier enabled sketch with ID `outline`. The default direction follows
the plane normal. Use `"direction": "reverse"` to go the other way. A cut uses
`"mode": "subtract"` against the existing body. To drill several holes, sketch the
discs together and subtract once. Each operation must leave exactly one connected
solid, so a first additive extrusion of disconnected discs fails.

The backend supports fixed extrusion depths. Parameter expressions and tracking
a specific face through topology changes are future work.
