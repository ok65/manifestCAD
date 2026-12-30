# ManifestCAD — development plan (proposed)

## Product goal

A clean, viewport-first parametric mechanical CAD application for functional parts and 3D printing. The user selects geometry, uses hierarchical radial marking menus to express intent, and manipulates or dimensions the feature in context. Avoid permanent toolbars and unnecessary dialogs.

The first usable release should let someone design a simple mounting bracket from sketches, extrusions and cuts, dimension it, edit earlier features, save/reopen the design, and export a STEP or STL file.

## Architecture

The application has three top-level packages inside `manifestcad/`. Add new work to
a responsibility-specific subpackage. Keep each class in its own file, with related
stateless functions in focused utility modules. Discuss a fourth top-level package
with the project owner before creating it.

| Package | Owns | Subpackages |
| --- | --- | --- |
| `parametric_model` | Authoritative JSON, operation edits, history, autosave and the generator protocol | `document`, `storage`, `contracts` |
| `model_3d` | Evaluate active operations, build sketch profiles and solids, describe pickable geometry, control the camera | `generation`, `features`, `sketches`, `results`, `selection`, `camera` |
| `ui` | Host the viewport, interpret gestures, highlight geometry, present selection and issue commands | `viewport`, `selection` |

The caller wires a document snapshot to a generator and passes its `BuildResult` to
`TkViewport.display()`. The parametric model can run with the standard library alone.
Geometry generation and camera control are independent of Tk. The UI owns the window
and asks the camera controller to perform actions in model coordinates or pixels.

### Selection and commands

1. Tk forwards pointer positions to OpenCascade AIS, which performs hit testing and highlighting.
2. The viewport reads AIS on demand. `viewport.selection` returns an immutable
   `SelectionState` with a separate `hovered` pick and a tuple of `selected` picks.
   UI commands can listen for `<<SelectionChanged>>` and read this snapshot.
3. Each `GeometryPick` identifies the kind (face, edge or vertex), the producing
   solid's operation ID and the actual subshape in that build. The solid ID identifies
   the last body operation. Individual faces can originate further back in history.
4. A command checks its selection requirements, then passes geometry to the 3D package.
   For example, **N** sends one selected planar face to `CameraController.normal_to()`.
   Hover alone never changes the command target.
5. Displaying a new result clears hover and selection. Discard old snapshots after
   redisplay. S4 will resolve persistent design references using feature provenance
   and geometric evidence before committing a face attachment to JSON.

Keep build123d/OCP as the provisional geometry backend, OCCT AIS as the provisional viewport, Tkinter as the provisional GUI shell and PlaneGCS as a candidate constraint solver. Validate integrations before committing to them. Prefer native geometry in memory; STEP/STL are exports, not the document format.

### Rules

- Metadata, global parameters, ordered operations and timeline cursor are persisted as JSON.
- Sketches are operations with immutable IDs, local 2D geometry, placement and constraints. A sketch can exist before a solid and be consumed by later operations.
- Do not silently create forward references or cycles. Reattaching a sketch to a face requires an earlier producer; if the desired face is later in the timeline, report the dependency issue before attempting a reorder.
- Generated geometry is replaceable. Selection references include the producing feature and stable semantic identity, not a transient numeric face index alone.
- Rollback is different from undo: rollback changes the evaluated history prefix; undo reverses edits.
- Backend errors identify the operation and cause. Do not misidentify geometry or silently discard unsupported design intent.
- No large framework commitments until the feasibility spikes pass.

## Development slices

Each slice ends in a runnable demonstration and focused tests. The slices are dependency-ordered, not calendar promises.

| Slice | Deliverable | Exit demonstration |
|---|---|---|
| S0 — Baseline (done) | v0.1 JSON document, history, autosave, minimal geometry adapter | Drilled cube; rollback restores full cube; STEP round-trip; 25 tests passed in cloud |
| S1 — Sketch-first geometry (complete) | Sketch-only build result, basic profile creation and extrusion | Using JSON alone, define rectangle/circle on datum, view its profile output, extrude, edit dimensions and regenerate |
| S2 — Interactive viewport spike (next) | Native shape display and picking; GUI-independent viewport contract | Render generated solid; orbit/pan/zoom; pick face/edge/vertex; display a temporary line/plane and align camera |
| S3 — First vertical UI slice | Radial command registry, contextual menu, numeric feature input and history | Create a sketch and extrude from the viewport; change depth; save and reopen; no command-line interaction needed |
| S4 — Face sketches and snapping | Plane placement, selection references, existing geometry projection, cut | Select a planar face; create sketch, snap to a projected edge/vertex; cut a hole; regenerate after changing base dimensions |
| S5 — Constraint-driven sketches | Candidate solver adapter, constraint entities, dimensions and dragging | Draw a rectangle, apply coincidence/horizontal/vertical and dimensional constraints, edit width; extrusion updates |
| S6 — Useful mechanical features | Fillet/chamfer, reference planes, simple pattern/mirror; expand reference resolver | Design a mounting bracket, add holes/rounds, edit original dimensions without silently changing referenced edges |
| S7 — First usable release | Robust editing, undo/redo, failures, persistence, export, packaging | Build a bracket from blank project through final export entirely in UI; reopen, rollback, edit, export again |

### S1 — Sketch-first geometry (complete)

Verified on Windows with Python 3.12 and build123d 0.10.0. All 37 headless tests passed.
`python -m examples.sketch_first` regenerated the edited plate after rollback, rollforward
and reopening, then cut six holes in one operation.

- Agree a small build-result contract returning generated solids and sketch/reference geometry, with per-feature IDs and diagnostics (backend-neutral public API; native handles allowed inside result). Preserve or explicitly migrate the current output_model() behaviour.
- Support a sketch as the first operation on XY, XZ or YZ datum planes; no solid required. Use explicit plane origin/orientation and local coordinates.
- Represent circle and rectangle profiles (rectangle may expand to identified lines/points); closed-profile validation. Keep constraint data in the document; report unsupported nonempty constraints until solver is integrated.
- Add fixed-depth additive extrude from a named profile to create the first solid; exercise subtractive extrusion against an existing body.
- Support reassignment of a sketch's plane to an earlier valid reference as appropriate; arbitrary face naming deferred to S4.
- Verify sketch-only build is not mistaken for empty output, stable IDs and rollback, dimensional changes and invalid/forward references. Test with analytic expected areas and volumes. Preserve single-writer autosave semantics.

**Acceptance:** New document → sketch → inspect profile → extrude → edit sketch dimension → different valid solid → rollback to sketch-only → rollforward → save/reopen → same valid geometry. Include a runnable example and tests.

### S2 — Viewport feasibility spike (next)

#### Viewport design rules for S2 and later slices

- **Context is king.** Show controls when the selection or active task makes them useful. Dismiss temporary controls when the task ends or the user cancels.
- **Static buttons are the enemy.** Default to contextual actions. Require a specific reason for any permanent button.
- **CAD first.** Give the model the full window by default. Let menus, dimensions and history borrow space temporarily without resizing or moving the view.

For S2, test a clear idle viewport, local hover and selection feedback, and a temporary
plane and line that can be dismissed together. Keep the radial command menu and
numeric editing in S3.

- Verify build123d/OCP native geometry can be handed directly to AIS. Test the chosen GUI integration (Tkinter if practical); use a different shell only if the embedding spike demands it.
- Test relevant desktop environment(s), especially Windows if that is the intended client; cloud headless tests alone cannot prove interactive graphics work.
- Display model and overlay/construction objects separately. Select faces, edges, vertices; map selection to underlying shape and feature; ray-to-plane coordinate conversion.
- Provide an interface with display(result), selection events, camera actions, overlay and redraw, independent of the document class.

**Acceptance:** A runnable window renders and selects the actual solid from S1; an arbitrary sketch line can be displayed on a chosen plane without changing the solid. Record dependency/platform findings and fallbacks.

### S3 — First vertical UI slice

- Implement a reusable contextual command registry and hierarchical radial menu; fixed sector positions where practical, disabled invalid commands, centre/back and escape/cancel.
- Minimal workflow: create sketch on a datum plane, draw circle/rectangle or enter size, select closed profile, extrude with preview and numeric depth, commit through the document.
- Minimal history and parameter inspector; undo of uncommitted gestures via cancel. No permanent toolbar requirement.
- Viewport updates from generator output only; preserve separation between preview and committed geometry.

**Acceptance:** A user can start with an empty project and produce a solid, modify the extrusion, navigate the history and save/reopen without Python scripts.

### S4 — Face sketches, references and snapping

- Before expanding features, define the selection/reference contract. Test deterministic primitive and sketch-derived names, feature provenance and selected-point/normal evidence. Inspect OCCT operation-history availability from OCP/build123d. Do not attempt a universal naming algorithm initially.
- Plane attachment, orthographic sketch mode, coordinate projection, snap to vertex/edge/centre and distinguish one-time positional snap from persistent associative reference.
- Add a hole via sketch and subtractive extrusion; handle invalid references explicitly (reselect or report broken).
- Enforce backwards dependencies, and test dimensional changes, deletion, suppression, and a split or merged face that cannot be resolved uniquely.

**Acceptance:** A sketch attached to a valid earlier planar face stays on that plane after a straightforward dimensional edit; a broken or ambiguous reference produces an actionable diagnostic rather than a wrong cut.

### S5 — Constraint-driven sketches

- Prototype PlaneGCS (or a suitable alternative) on target platform; verify drag solving, conflicts and degrees of freedom before adopting it.
- Start with coincidence, horizontal/vertical, fixed point, distance, diameter/radius; extend to parallel/perpendicular/tangency only after basic solver behaviour is reliable.
- Store constraint definitions and initial/solved entity coordinates in an agreed form; solve in local sketch coordinates before producing CAD profiles.
- In-viewport dimension editing, solve feedback, invalid/underconstrained profile handling.

**Acceptance:** Stable sketch entity IDs survive dimension editing; a constrained rectangle drives a solid; conflicting constraints show an error and do not silently commit invalid geometry.

### S6 — Useful mechanical features

- Add fixed-depth cuts, fillet/chamfer, datum planes and simple mirror/pattern commands incrementally; each operation gets an adapter, validation, contextual command, preview and test case.
- Extend provenance tracking to the new operation(s); verify ambiguity behaviour before enabling general face/edge selection.
- Demonstrate bracket with mounting holes and rounded edges; confirm saved JSON reproduces source geometry.
- Defer loft/sweep, assemblies and complex surfacing unless required for the bracket workflow.

### S7 — Usable release

- Implement undo/redo of committed edits separately from the feature cursor, transactions for multi-step commands and a clear failure/repair workflow.
- Provide useful save/open, export STEP/STL, units, keyboard controls and a minimal history/inspector.
- Add cross-platform smoke tests and packaging on supported desktop platforms. Document setup and known constraints.
- End-to-end acceptance with a functional mounting bracket; compare analytic checks, save/reopen, rollback, edit and export/reimport.

## Definition of done for every slice

- Working code in Git, small reviewable commits, a runnable example or manual demonstration.
- Existing regression tests pass; focused new automated tests for the new behaviour. Record actual desktop manual tests separately from headless automated tests.
- Update interface/schema documentation when the contract changes. Version migrations are explicit.
- No hidden global state across subsystem boundaries; reproducible file and model generation.
- Known limitations and deferred decisions documented; no pretend support for operations that are not implemented.

## Architectural checkpoints

Raise reasoning depth for these decisions, then return to lightweight implementation when the contracts and tests are settled:

1. Build-result contract and sketch/profile/plane identities (S1).
2. Native viewport integration, selection identity and coordinate transforms (S2–S4).
3. Persistent topology resolution for changed geometry and solver integration (S4–S5).

Keep the first usable release single-body and sketch/extrude focused. Multiple bodies, assembly constraints, advanced surface modelling, drawings, optimised caching and universal topological naming are beyond the initial scope.

## Initial development backlog

- [x] S1.1 Define result and geometry reference interfaces.
- [x] S1.2 Add datum sketch, closed profile geometry and sketch-only result.
- [x] S1.3 Add sketch-first additive extrusion regression tests.
- [x] S1.4 Verify plane reassignment rules and reject invalid backward/forward references.
- [x] S1.5 Add example, update documentation and rerun full regression suite.
- [ ] S2.1 Spike native OCCT AIS viewport integration.
- [ ] S2.2 Prove selection and overlay interface.

## Future Features Backlog

43 feature candidates · Unprioritised · 21 implemented · 22 open

Strikethrough marks features available in the desktop app.

### General features (5)

- ~~Save, load and new document~~ — New and Open with autosave after completed edits.
- Part and assembly document types — Part documents are available. Assembly documents are pending.
- Traffic-light build status indicators
- Problem diagnosis tool
- ~~Radial menu for viewport and overlay controls~~ — Camera, view modes and tree visibility.

### Modelling operations (8)

- ~~Cut~~
- ~~Extrude~~
- Fillet
- Chamfer
- Revolved extrusion
- Revolved cut
- ~~Measurement tool~~
- Hole wizard

### Sketch tools (15)

- ~~Smart dimension~~ — Select geometry and choose **mm** to set a length, radius, spacing or offset.
- ~~Rectangle / square~~
- ~~Circle~~
- ~~Arc~~
- ~~Fillet~~
- Trim
- Slot
- Text
- Spline
- Point
- Offset entities
- Mirror entities
- Linear pattern
- Circular pattern
- ~~Polygon~~

### Sketch constraints (9)

- ~~Coincident~~
- ~~Horizontal~~
- ~~Vertical~~
- ~~Midpoint~~
- ~~Centre~~ — Snap to a centre or constrain two centres to coincide.
- ~~Collinear~~
- ~~Perpendicular~~
- ~~Parallel~~
- ~~Equal~~ — Equal line lengths.

### Assembly mates (6)

- Coincident
- Perpendicular
- Offset distance
- Offset angle
- Concentric
- Tangent
