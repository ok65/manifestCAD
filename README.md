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
Choose **File → Open…** (Ctrl+O) to switch to another JSON model, or pass its
path at launch, for example `python app.py "my part.json"`.

Use **File → New…** (Ctrl+N) and choose a new filename. ManifestCAD autosaves
completed edits to that file. Select **XY**, **XZ** or **YZ** to draw the first
sketch, then finish the sketch and extrude it to make the first solid.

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
right for **Camera**, left for **Measure**, down for **Select** and up for **Sketch**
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

Drag through **Camera → View** and release over a display style. The check mark
shows the current style. **Shaded** fills the faces, **Wireframe** shows every
edge, **Partial** dots the hidden edges and **Line** shows only visible outlines.
Click the top of the orientation cube to look down on the part.

**Camera → Normal to** targets the hovered flat face. Over empty space, a single
selection supplies the target. The camera keeps world Z upright and uses +Y
for top views and −Y for bottom views, matching the orientation cube.

A selected planar face takes priority for **Sketch**.
With no selection, the wheel uses the flat face under the pointer.

### Draw and edit shapes on a face

1. Click a flat face. Hold the right button, drag up through **Sketch**, then
   slightly left into **Coincident** and release. **Offset** is disabled.
   The app saves an empty sketch and fits the face squarely into view.
2. Right-drag through **Shapes**. Choose **Line**, **Arc**, **Circle**, **Square**,
   **Rectangle** or **Polygon**. Release on the tool to reuse its last settings.
   For circles, squares and rectangles, continue to the third ring to change placement. Each
   tool remembers its last choice independently for this session.
3. Click twice or press, drag and release. The tool stays active.
   - **Arc** uses three picks. Choose the centre, then the start and end.
     The start sets the radius. The arc sweeps anticlockwise to the final direction.
   - **Rectangle** starts at a corner by default. Pick the opposite corner to finish.
   - **Polygon** accepts a whole number of sides from three upwards. Press Enter,
     then pick the centre and a vertex. Each side is individually selectable.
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

Squares, rectangles and polygons are closed loops of constrained lines. Click a
side between its endpoints to select it. Ctrl-click to add or remove more sides.
Select two lines sharing a corner, click **Fillet** and enter a radius in mm.
Enter applies the preview. Esc cancels. Click the saved radius to edit it.

**Ctrl+C** copies selected geometry, **Ctrl+V** pastes and **Ctrl+D** duplicates
the selection. **Ctrl+A** selects the whole sketch. Copies keep relationships
between selected items. Click a constraint badge or hover and press **Delete**
to remove it immediately. Click a dimension to edit its value.

While drawing or dragging a vertex, the orange marker previews the relationship
that will be saved. A square marks a coincident vertex, endpoint, corner or centre.
A triangle marks the midpoint of a straight edge. A ring marks a point on a
line or circle. Vertices and midpoints take priority over the underlying edge.
The same picks work on the teal model projections. The links follow edits to
the target and can be removed like other sketch constraints.
Use the wheel to zoom or middle-drag to pan.

The desktop window shares one dictionary-backed `Config` from
`manifestcad/ui/config.py`. `settings["snap_distance_px"]` sets the capture
distance in screen pixels. Set it to zero to disable snapping. The separate
`drag_threshold_px` setting distinguishes drags from click jitter.

After finishing a closed sketch, right-drag its blue outline or its tree row
to **Feature → Extrude** or **Feature → Cut**. You can also select the sketch
first and right-drag anywhere in the viewport. Drag the arrow or type a depth
in the floating field. Drag the **Extrude** or **Cut** label to park the controls
anywhere in the viewport for that operation. Gold shows the extrusion sweep.
For a cut, yellow outlines the full sweep and red shows the material removed.
Use **Flip** or drag through the sketch plane to reverse the arrow. Press
**Enter** to apply or **Esc** to cancel. Extrude defaults along the sketch normal.
Cut defaults to the reverse direction and requires an existing solid.
For a through-hole, enter a depth at least as large as the thickness along the cut.
New features start collapsed in the tree. Click the arrow beside a feature to
show its sketch.

Double-click a nested sketch to edit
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

Hover over a feature and click the bent arrow beside its name to rebuild through
that feature. A left arrow rolls back and a right arrow rolls forward. The last
active operation is underlined. Later operations stay grey until you roll forward.
Use the arrow beside the part name to return to the start. The cursor autosaves
with the model, and the full history stays available.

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
With the drawing tool cleared, hover to highlight the point or outline that a
click will select. The pointer projects onto the sketch plane. The pick radius
stays the same size on screen as you zoom. Drag a blue point or outline to move it.
Dark points and outlines are fully constrained. Click a point to fix it or
a circle rim to set its radius. **Ctrl-click** a second item to see applicable
constraints near the pointer. Hover a button for its name.

**Driving dimensions.** Click a line for length or a circle rim for radius,
then choose **mm**. For point spacing or a perpendicular offset, click a point
and Ctrl-click another point or a straight edge. Choose **mm** and type a
positive size in the floating editor. The sketch previews changes as you type.
Enter or Apply saves the size, and Esc or Cancel discards the edit. Click the
number on a dimension arrow to change it. Drag the editor by its title to move it.

**Model references.** Teal dashed edges and square markers show the earlier
solid projected onto the sketch plane. Pick one and Ctrl-click a sketch item
in either order. Alt-click picks through overlapping sketch geometry.
Snapping a new node to a model vertex or circular edge centre also links it.
The projected geometry stays fixed during sketch edits and contributes no
edges to extrusions.

- Pair a sketch node with a vertex for coincidence, alignment or distance.
- Pair a node with a straight edge for midpoint, point on line or offset.
  Pair a sketch line with the edge and choose **mm** to set the perpendicular
  distance between them. This keeps the line parallel to the edge. You can also
  choose parallel, perpendicular, collinear or equal length separately.
- Pick a full circular edge parallel to the sketch plane to use its centre.
  Pair a node with its rim for Point on circle. Partial arcs expose endpoints.

- Two points support coincidence, distance and horizontal or vertical alignment.
  Select two circle or rectangle outlines to use their centres.
- A point and a line support midpoint, point on line and perpendicular distance
  to the extended line.
- Two lines support parallel, perpendicular, collinear and equal length.

Click a sketch outline and use the dashed-line button to switch between profile
and construction geometry. Dashed guides keep their snaps and constraints and
are excluded from extrusions and cuts. The bin button or Delete key removes
the selected sketch geometry and its attached constraints.

Hover a saved icon to highlight its geometry. Click a dimension to edit it.
Press Delete over a badge to remove the relationship. Esc clears selection.
The editor saves solved coordinates and constraints together. Each reference
uses a zero-based geometry index or a model selector together with a part name.
Keep sketch geometry in order when editing JSON. Regeneration follows changes
to referenced geometry. If a change invalidates a selector, the edit fails
and the previous model stays available.

### Extrusion

Use `{"profile": "outline", "mode": "add", "depth": 5}` to extrude every filled
region of the earlier enabled sketch with ID `outline`. The default direction follows
the plane normal. Use `"direction": "reverse"` to go the other way. A cut uses
`"mode": "subtract"` against the existing body. To drill several holes, sketch the
discs together and subtract once. Each operation must leave exactly one connected
solid, so a first additive extrusion of disconnected discs fails.

The backend supports fixed extrusion depths. Parameter expressions and tracking
a specific face through topology changes are future work.
