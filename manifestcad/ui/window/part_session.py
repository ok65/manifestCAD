"""Keep the open JSON model and its last successful geometry together."""
from pathlib import Path
from uuid import uuid4

from ...model_3d import Build123dGenerator
from ...parametric_model import DocumentError, ParametricModel
from ...parametric_model.storage.document_io import parse_json


class PartSession:
    """Evaluate pending changes before allowing the model to autosave them."""

    def __init__(self, path: Path):
        self._generator = Build123dGenerator()
        self.path = path.resolve()
        self.reload()

    @property
    def name(self) -> str:
        return self.model.metadata.get("name") or self.path.stem

    def reload(self):
        """Adopt external edits only after both decoding and regeneration succeed."""
        model = ParametricModel.load(self.path)
        result = self._generator.build(model.active_document())
        self.model, self.result = model, result

    def _apply(self, change):
        """Regenerate an unbound draft before applying the same change to disk."""
        draft = ParametricModel(document=self.model.document)
        change(draft)
        result = self._generator.build(draft.active_document())
        change(self.model)
        self.result = result

    def create_sketch(self, plane: dict) -> str:
        names = {operation["name"] for operation in self.model.operations}
        number = 1
        while f"Sketch {number}" in names:
            number += 1
        operation_id = uuid4().hex
        parameters = {"plane": plane, "geometry": [], "constraints": []}
        self._apply(lambda model: model.add_operation(
            "sketch", parameters, name=f"Sketch {number}", operation_id=operation_id,
        ))
        return operation_id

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

    def add_entities(self, operation_id: str, entities) -> None:
        """Commit geometry as one regenerable edit, including a complete line loop."""
        if operation_id not in self.result.profiles:
            raise DocumentError("Expected an active, enabled sketch.")
        parameters = self.model.get_operation(operation_id)["parameters"]
        for entity in entities:
            parameters["geometry"].append({
                **entity, "id": uuid4().hex, "constraint": "default",
            })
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
                for other in self.model.operations:
                    if other["type"] == "extrude" and other["parameters"].get("profile") == profile:
                        raise DocumentError(f"Sketch already used by {other['name']}.")
        changes = dict(name=name, enabled=enabled, parameters=parameters)

        self._apply(lambda model: model.edit_operation(operation_id, **changes))
