"""ManifestCAD's backend-independent, autosaving parametric document."""
from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from ..contracts.geometry_generator import GeometryGenerator
from ..storage.document_io import atomic_write, check_disk, decode, encode
from .document_error import DocumentError
from .validation import SCHEMA_VERSION, json_copy, validate


class ParametricModel:
    """Owns the authoritative JSON document, independently of any CAD/GUI library.

    The cursor is the number of operations available at the current build state.
    Rollback never deletes operations. Adding at the cursor inserts into history.
    Every successful mutation is autosaved when the model is bound to a file.
    This class is intended for a single writer; it is not thread-safe.
    """

    def __init__(self, *, name: str = "Untitled", units: str = "mm",
                 document: dict[str, Any] | None = None,
                 generator: GeometryGenerator[Any] | None = None):
        self._doc = validate(document if document is not None else {
            "metadata": {
                "schema_version": SCHEMA_VERSION, "id": uuid4().hex,
                "name": name, "units": units,
            },
            "parameters": {},
            "operations": [],
            "timeline": {"cursor": 0},
        })
        self._path: Path | None = None
        self._disk_bytes: bytes | None = None
        self.generator = generator

    @classmethod
    def load(cls, path: str | Path, *, generator: GeometryGenerator[Any] | None = None) -> ParametricModel:
        path = Path(path).resolve()
        raw = path.read_bytes()
        model = cls(document=decode(raw), generator=generator)
        model._path, model._disk_bytes = path, raw
        return model

    @classmethod
    def create(cls, path: str | Path, **kwargs: Any) -> ParametricModel:
        model = cls(**kwargs)
        model.save(path)
        return model

    @property
    def path(self) -> Path | None:
        return self._path

    @property
    def document(self) -> dict[str, Any]:
        return json_copy(self._doc)

    @property
    def metadata(self) -> dict[str, Any]:
        return self.document["metadata"]

    @property
    def parameters(self) -> dict[str, Any]:
        return self.document["parameters"]

    @property
    def operations(self) -> list[dict[str, Any]]:
        return self.document["operations"]

    @property
    def cursor(self) -> int:
        return self._doc["timeline"]["cursor"]

    @property
    def operation_count(self) -> int:
        return len(self._doc["operations"])

    def _index(self, operation_id: str) -> int:
        for index, op in enumerate(self._doc["operations"]):
            if op["id"] == operation_id:
                return index
        raise KeyError(operation_id)

    def get_operation(self, operation_id: str) -> dict[str, Any]:
        return json_copy(self._doc["operations"][self._index(operation_id)])

    def _commit(self, candidate: dict[str, Any]) -> None:
        candidate = validate(candidate)
        if self._path is not None:
            check_disk(self._path, self._disk_bytes)
            if candidate != self._doc:
                raw = encode(candidate)
                atomic_write(self._path, raw, create=False)
                self._disk_bytes = raw
        self._doc = candidate

    def save(self, path: str | Path | None = None) -> Path:
        """Bind an in-memory model, or save to a new file without overwriting it."""
        target = Path(path).resolve() if path is not None else self._path
        if target is None:
            raise ValueError("Provide a destination path for the first save")
        if target == self._path:
            check_disk(self._path, self._disk_bytes)
            return target  # Autosave already persisted all committed edits.
        raw = encode(self._doc)
        atomic_write(target, raw, create=True)
        self._path, self._disk_bytes = target, raw
        return target

    def reload(self) -> None:
        """Explicitly adopt external changes; invalid files leave memory unchanged."""
        if self._path is None:
            raise ValueError("No backing file")
        raw = self._path.read_bytes()
        doc = decode(raw)
        self._doc, self._disk_bytes = doc, raw

    def add_operation(self, operation_type: str, parameters: dict[str, Any] | None = None,
                      *, name: str | None = None, operation_id: str | None = None,
                      enabled: bool = True, index: int | None = None) -> str:
        """Insert at the cursor by default, preserving the later operations."""
        doc = self.document
        index = self.cursor if index is None else index
        if type(index) is not int or not 0 <= index <= self.operation_count:
            raise IndexError("Operation insertion index out of range")
        op_id = uuid4().hex if operation_id is None else operation_id
        doc["operations"].insert(index, {
            "id": op_id,
            "name": operation_type if name is None else name,
            "type": operation_type,
            "enabled": enabled,
            "parameters": {} if parameters is None else parameters,
        })
        if index <= self.cursor:
            doc["timeline"]["cursor"] += 1
        self._commit(doc)
        return op_id

    def remove_operation(self, operation_id: str) -> dict[str, Any]:
        """Remove an operation. Downstream references are not rewritten."""
        index = self._index(operation_id)
        doc = self.document
        removed = doc["operations"].pop(index)
        if index < self.cursor:
            doc["timeline"]["cursor"] -= 1
        self._commit(doc)
        return removed

    def edit_operation(self, operation_id: str, *, name: str | None = None,
                       parameters: dict[str, Any] | None = None,
                       enabled: bool | None = None) -> None:
        """Update supplied fields; parameters replaces the whole parameter object."""
        doc = self.document
        op = doc["operations"][self._index(operation_id)]
        if name is not None:
            op["name"] = name
        if parameters is not None:
            op["parameters"] = parameters
        if enabled is not None:
            op["enabled"] = enabled
        self._commit(doc)

    def update_operation_parameters(self, operation_id: str, changes: dict[str, Any]) -> None:
        """Shallow-update top-level operation parameters."""
        params = self.get_operation(operation_id)["parameters"]
        params.update(changes)
        self.edit_operation(operation_id, parameters=params)

    def set_parameter(self, name: str, value: Any) -> None:
        doc = self.document
        doc["parameters"][name] = value
        self._commit(doc)

    def remove_parameter(self, name: str) -> None:
        doc = self.document
        del doc["parameters"][name]
        self._commit(doc)

    def update_metadata(self, changes: dict[str, Any]) -> None:
        if {"id", "schema_version"} & changes.keys():
            raise DocumentError("Document ID and schema version are immutable")
        doc = self.document
        doc["metadata"].update(changes)
        self._commit(doc)

    def seek(self, cursor: int) -> int:
        if type(cursor) is not int or not 0 <= cursor <= self.operation_count:
            raise IndexError("Timeline cursor out of range")
        doc = self.document
        doc["timeline"]["cursor"] = cursor
        self._commit(doc)
        return self.cursor

    def rollback(self, steps: int = 1) -> int:
        if type(steps) is not int or steps < 0:
            raise ValueError("steps must be a non-negative integer")
        return self.seek(max(0, self.cursor - steps))

    def rollforward(self, steps: int = 1) -> int:
        if type(steps) is not int or steps < 0:
            raise ValueError("steps must be a non-negative integer")
        return self.seek(min(self.operation_count, self.cursor + steps))

    def active_document(self, *, cursor: int | None = None) -> dict[str, Any]:
        """Detached build input; retains suppressed operations for diagnostics."""
        cursor = self.cursor if cursor is None else cursor
        if type(cursor) is not int or not 0 <= cursor <= self.operation_count:
            raise IndexError("Timeline cursor out of range")
        doc = self.document
        doc["operations"] = doc["operations"][:cursor]
        doc["timeline"]["cursor"] = cursor
        return doc

    def output_model(self, *, cursor: int | None = None,
                     generator: GeometryGenerator[Any] | None = None) -> Any:
        """Return backend-defined geometry, without changing history or the file.

        The backend must skip operations whose enabled flag is false.
        """
        backend = self.generator if generator is None else generator
        if backend is None:
            raise RuntimeError("No geometry generator configured")
        return backend.generate(self.active_document(cursor=cursor))
