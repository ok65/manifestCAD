"""ManifestCAD's backend-independent, autosaving parametric document."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Protocol, TypeVar
from uuid import uuid4

T = TypeVar("T", covariant=True)
SCHEMA_VERSION = 1


class DocumentError(ValueError):
    """Invalid parametric document or operation."""


class FileConflictError(RuntimeError):
    """The backing file changed since it was last read or written."""


class GeometryGenerator(Protocol[T]):
    def generate(self, document: dict[str, Any]) -> T:
        """Generate geometry from a detached document containing active operations."""
        ...


def _json_copy(value: Any) -> Any:
    """Copy JSON-compatible values and reject lossy or non-finite values."""
    def check(v: Any) -> None:
        if v is None or type(v) in (str, bool, int, float):
            return
        if isinstance(v, list):
            for item in v:
                check(item)
        elif isinstance(v, dict):
            for key, item in v.items():
                if not isinstance(key, str):
                    raise DocumentError("JSON object keys must be strings")
                check(item)
        else:
            raise DocumentError(f"Not a JSON value: {type(v).__name__}")
    try:
        # json.dumps checks circular references before our recursive type check.
        encoded = json.dumps(value, allow_nan=False)
        check(value)
        return json.loads(encoded)
    except (TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise DocumentError(str(exc)) from exc


def _validate(document: dict[str, Any]) -> dict[str, Any]:
    doc = _json_copy(document)
    if not isinstance(doc, dict):
        raise DocumentError("Document must be an object")
    for field in ("metadata", "parameters", "timeline"):
        if not isinstance(doc.get(field), dict):
            raise DocumentError(f"{field} must be an object")
    if type(doc["metadata"].get("schema_version")) is not int or doc["metadata"]["schema_version"] != SCHEMA_VERSION:
        raise DocumentError("Unsupported schema version")
    ops = doc.get("operations")
    if not isinstance(ops, list):
        raise DocumentError("operations must be an array")
    ids = set()
    for op in ops:
        if not isinstance(op, dict):
            raise DocumentError("Each operation must be an object")
        for field in ("id", "type", "name"):
            if not isinstance(op.get(field), str) or not op[field].strip():
                raise DocumentError(f"Operation {field} must be a non-empty string")
        if op["id"] in ids:
            raise DocumentError(f"Duplicate operation ID: {op['id']}")
        ids.add(op["id"])
        if type(op.get("enabled")) is not bool:
            raise DocumentError("Operation enabled must be a boolean")
        if not isinstance(op.get("parameters"), dict):
            raise DocumentError("Operation parameters must be an object")
    cursor = doc["timeline"].get("cursor")
    if type(cursor) is not int or not 0 <= cursor <= len(ops):
        raise DocumentError("Timeline cursor must be between zero and operation count")
    return doc


def _encode(doc: dict[str, Any]) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _decode(raw: bytes) -> dict[str, Any]:
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise DocumentError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result
    try:
        return _validate(json.loads(raw, object_pairs_hook=unique_keys))
    except (ValueError, UnicodeError) as exc:
        raise DocumentError(f"Invalid document: {exc}") from exc


def _atomic_write(path: Path, data: bytes, *, create: bool) -> None:
    """Publish a complete file, never overwriting an existing file on creation."""
    fd, filename = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(filename)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if create:
            os.link(temp, path)  # Atomic no-overwrite publication.
        else:
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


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
        self._doc = _validate(document if document is not None else {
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
        model = cls(document=_decode(raw), generator=generator)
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
        return _json_copy(self._doc)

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
        return _json_copy(self._doc["operations"][self._index(operation_id)])

    def _check_disk(self) -> None:
        if self._path is not None:
            try:
                current = self._path.read_bytes()
            except FileNotFoundError as exc:
                raise FileConflictError(f"Backing file disappeared: {self._path}") from exc
            if current != self._disk_bytes:
                raise FileConflictError(f"Backing file was changed externally: {self._path}; reload before editing")

    def _commit(self, candidate: dict[str, Any]) -> None:
        candidate = _validate(candidate)
        if self._path is not None:
            self._check_disk()
            if candidate != self._doc:
                raw = _encode(candidate)
                _atomic_write(self._path, raw, create=False)
                self._disk_bytes = raw
        self._doc = candidate

    def save(self, path: str | Path | None = None) -> Path:
        """Bind an in-memory model, or save to a new file without overwriting it."""
        target = Path(path).resolve() if path is not None else self._path
        if target is None:
            raise ValueError("Provide a destination path for the first save")
        if target == self._path:
            self._check_disk()
            return target  # Autosave already persisted all committed edits.
        raw = _encode(self._doc)
        _atomic_write(target, raw, create=True)
        self._path, self._disk_bytes = target, raw
        return target

    def reload(self) -> None:
        """Explicitly adopt external changes; invalid files leave memory unchanged."""
        if self._path is None:
            raise ValueError("No backing file")
        raw = self._path.read_bytes()
        doc = _decode(raw)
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
