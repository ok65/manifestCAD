"""Keep the open JSON model and its last successful geometry together."""
from math import isclose
from pathlib import Path
from uuid import uuid4

from ...model_3d import Build123dGenerator
from ...model_3d.sketches.constraints import check_schema, snapped_constraints, stored_constraints
from ...model_3d.sketches.legacy import expand_rectangles
from ...parametric_model import DocumentError, ParametricModel
from ...parametric_model.storage.document_io import parse_json


class PartSession:
    """Evaluate pending changes before allowing the model to autosave them."""

    def __init__(self, path: Path):
        self._generator = Build123dGenerator()
        self.open(path)

    @property
    def name(self) -> str:
        return self.model.metadata.get("name") or self.path.stem

    def reload(self):
        self.open(self.path)

    def open(self, path: Path, *, create=False):
        """Keep the current document bound until its replacement is ready."""
        path = path.resolve()
        model = ParametricModel(name=path.stem) if create else ParametricModel.load(path)
        result = self._generator.build(model.active_document())
        if create:
            model.save(path)
        self.path, self.model, self.result = path, model, result
        self.editing_sketch = None

    def _apply(self, change, *, require_volume_change=False):
        """Regenerate an unbound draft before applying the same change to disk."""
        draft = ParametricModel(document=self.model.document)
        change(draft)
        result = self._generator.build(draft.active_document())
        if require_volume_change and self.result.solid is not None:
            if isclose(self.result.solid.volume, result.solid.volume, rel_tol=1e-12, abs_tol=1e-12):
                raise DocumentError("Feature has no effect on the solid. Check the direction and depth.")
        change(self.model)
        self.result = result

    def seek(self, cursor: int) -> None:
        """Rebuild through the requested history position before autosaving it."""
        self._apply(lambda model: model.seek(cursor))

    def _create_operation(self, kind, label, parameters) -> str:
        names = {operation["name"] for operation in self.model.operations}
        number = 1
        while f"{label} {number}" in names:
            number += 1
        operation_id = uuid4().hex
        self._apply(lambda model: model.add_operation(
            kind, parameters, name=f"{label} {number}", operation_id=operation_id,
        ), require_volume_change=kind == "extrude")
        return operation_id

    def create_sketch(self, plane: dict) -> str:
        parameters = {"plane": plane, "geometry": [], "constraints": []}
        return self._create_operation("sketch", "Sketch", parameters)

    @property
    def _profile_owners(self):
        """Suppressed and rolled-back features still own their sketches."""
        return {op["parameters"]["profile"]: op["name"] for op in self.model.operations
                if op["type"] == "extrude" and isinstance(op["parameters"].get("profile"), str)}

    @property
    def available_profiles(self) -> set[str]:
        """Active, enabled sketches that can be used for a new feature."""
        return self.result.profiles.keys() - self._profile_owners.keys()

    def create_feature(self, profile_id: str, mode: str, depth: float, direction: str) -> str:
        if profile_id not in self.result.profiles:
            raise DocumentError("Expected an active, enabled sketch.")
        owner = self._profile_owners.get(profile_id)
        if owner:
            raise DocumentError(f"Sketch already used by {owner}.")
        parameters = {"profile": profile_id, "mode": mode, "depth": depth, "direction": direction}
        label = "Cut" if mode == "subtract" else "Extrude"
        return self._create_operation("extrude", label, parameters)

    @property
    def extruded_profiles(self):
        """Sketch IDs required to have closed boundaries at the current cursor."""
        return {op["parameters"]["profile"] for op in self.model.active_document()["operations"]
                if op["enabled"] and op["type"] == "extrude"}

    def add_circle(self, operation_id: str, centre, radius: float) -> None:
        """Append a circle in local sketch coordinates."""
        self.add_entity(operation_id, {"type": "circle", "centre": list(centre), "radius": radius})

    def add_entity(self, operation_id: str, entity: dict) -> None:
        self.add_entities(operation_id, [entity])

    def sketch_references(self, operation_id):
        """Use the preceding body even when later cuts obscure the sketch support."""
        from ...model_3d.sketches.projections import project

        operations = self.model.active_document()["operations"]
        index = next(i for i, op in enumerate(operations) if op["id"] == operation_id)
        source = next((op["id"] for op in reversed(operations[:index])
                       if op["enabled"] and op["type"] in ("box", "extrude")), None)
        if source is None:
            return []
        result = self.result
        if source != result.solid_id:
            result = self._generator.build(self.model.active_document(cursor=index))
        return project(result.solid, source, self.result.profiles[operation_id].plane)

    def _sketch_parameters(self, operation_id):
        if operation_id not in self.result.profiles:
            raise DocumentError("Expected an active, enabled sketch.")
        parameters = self.model.get_operation(operation_id)["parameters"]
        solved = self.result.profiles[operation_id].solved_geometry
        if solved is not None:
            parameters["geometry"] = solved.copy()
        return parameters

    def sketch_parameters(self, operation_id):
        """Give all editor commands the same solved, locally indexed entities."""
        parameters = self._sketch_parameters(operation_id)
        # Decompose legacy outlines for the editor only. Entering and leaving
        # a sketch without an edit must not rewrite the user's document.
        if operation_id == self.editing_sketch and any(e["type"] == "rectangle" for e in parameters["geometry"]):
            geometry, links = expand_rectangles(parameters["geometry"], parameters.get("constraints", []))
            parameters.update(geometry=geometry, constraints=links)
        return parameters

    def add_entities(self, operation_id: str, entities, *, snap=False, model_nodes=(), links=()) -> None:
        """Commit geometry as one regenerable edit, including a complete line loop."""
        parameters = self.sketch_parameters(operation_id)
        if snap:
            links = snapped_constraints(parameters["geometry"], entities, model_nodes)
        if links:
            parameters.setdefault("constraints", []).extend(links)
        for entity in entities:
            parameters["geometry"].append({
                **entity, "id": uuid4().hex, "constraint": "default",
            })
        self._apply(lambda model: model.edit_operation(operation_id, parameters=parameters))

    def fillet_corner(self, operation_id, first, second, radius):
        """Trim both lines and add the driving tangent arc in one regeneration."""
        from ...model_3d.sketches.fillet import fillet

        parameters = self.sketch_parameters(operation_id)
        geometry, links = fillet(parameters["geometry"], parameters.get("constraints", []),
                                 first, second, radius)
        geometry[-1].update(id=uuid4().hex, constraint="default")
        parameters.update(geometry=geometry, constraints=links)
        self._apply(lambda model: model.edit_operation(operation_id, parameters=parameters))

    def _selected_geometry(self, operation_id, indices):
        parameters = self.sketch_parameters(operation_id)
        selected = set(indices)
        size = len(parameters["geometry"])
        if not selected or any(type(i) is not int or not 0 <= i < size for i in selected):
            raise DocumentError("Select geometry in the current sketch.")
        return parameters, selected

    def toggle_construction(self, operation_id, indices):
        """Keep dimensions and snap references when switching the profile role."""
        parameters, selected = self._selected_geometry(operation_id, indices)
        geometry = parameters["geometry"]
        for index in selected:
            entity = geometry[index]
            geometry[index] = {**entity, "construction": not entity.get("construction", False)}
        self._apply(lambda model: model.edit_operation(operation_id, parameters=parameters))

    def delete_entities(self, operation_id, indices):
        """Remove incident constraints and remap surviving local indices in one edit."""
        parameters, removed = self._selected_geometry(operation_id, indices)
        geometry = parameters["geometry"]
        remaining = [i for i in range(len(geometry)) if i not in removed]
        remap = {old: new for new, old in enumerate(remaining)}
        parameters["geometry"] = [geometry[i] for i in remaining]
        # Model selectors are dictionaries. Only integer sketch references shift.
        kept = []
        for item in parameters.get("constraints", []):
            if any(isinstance(i, int) and i in removed for i, _ in item["refs"]):
                continue
            item["refs"] = [[remap[i] if isinstance(i, int) else i, part] for i, part in item["refs"]]
            kept.append(item)
        parameters["constraints"] = kept
        self._apply(lambda model: model.edit_operation(operation_id, parameters=parameters))

    def set_constraints(self, operation_id, constraints, drag=None, *, projected=()):
        """Commit solved coordinates and relationships together after regeneration."""
        from ...model_3d.sketches.solver import solve

        parameters = self.sketch_parameters(operation_id)
        size = len(parameters["geometry"])
        geometry = [*parameters["geometry"], *projected]
        check_schema(geometry, constraints)
        parameters["geometry"] = solve(geometry, constraints, drag)[:size]
        parameters["constraints"] = stored_constraints(geometry, constraints)
        self._apply(lambda model: model.edit_operation(operation_id, parameters=parameters))

    def edit(self, operation_id: str, *, name: str, enabled: bool, parameters_json: str):
        """Edit an existing operation by ID, preserving timeline order and references."""
        parameters = parse_json(parameters_json)
        if not isinstance(parameters, dict):
            raise DocumentError("Parameters must be a JSON object.")
        operation = self.model.get_operation(operation_id)
        if operation["type"] == "extrude":
            profile = parameters.get("profile")
            if isinstance(profile, str) and profile != operation["parameters"].get("profile"):
                owner = self._profile_owners.get(profile)
                if owner:
                    raise DocumentError(f"Sketch already used by {owner}.")
        changes = dict(name=name, enabled=enabled, parameters=parameters)

        self._apply(lambda model: model.edit_operation(operation_id, **changes))
