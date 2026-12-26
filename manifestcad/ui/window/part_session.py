"""Keep the open JSON model and its last successful geometry together."""
from pathlib import Path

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

        # An unbound draft uses exactly the same edit rules, without touching disk.
        draft = ParametricModel(document=self.model.document)
        draft.edit_operation(operation_id, **changes)
        result = self._generator.build(draft.active_document())
        self.model.edit_operation(operation_id, **changes)
        self.result = result
