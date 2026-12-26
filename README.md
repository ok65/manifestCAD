# ManifestCAD — parametric document prototype v0.1

The document is the authoritative model. A geometry generator consumes a snapshot and
returns backend-defined geometry. Neither the UI nor the viewport is required.

## Setup

Python 3.10+; core uses only the standard library. Run from the extracted project root.

    python -m pip install -e ".[geometry]"
    python -m unittest discover -s tests -v

The geometry extra pins build123d 0.10.0, tested with Python 3.12 in the cloud. Without
the extra, all core tests still run; integration tests skip.

## Example

    from manifestcad import ParametricModel
    from manifestcad.build123d_generator import Build123dGenerator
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

## Geometry generator

Implement `generate(document: dict) -> Any`. Return solids, native handles or a richer
geometry result as needed. The included build123d adapter only demonstrates one body,
a box (minimum corner at position), a single circular sketch in an XY or original box-top
plane, fixed-depth additive/subtractive extrusions, and native shape output. Dimensions
in the example are millimetres. It does not resolve global parameter expressions, sketch
constraints, arbitrary references, multiple bodies, or full persistent topology naming.
It reports unsupported operation types and invalid references, not silently substituting
different geometry. There is no viewport or UI.

The next architectural decision is the geometry result and topology-reference contract.
