"""Validate document structure and isolate JSON values from external changes."""
import json
from typing import Any

from .document_error import DocumentError

SCHEMA_VERSION = 1


def json_copy(value: Any) -> Any:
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


def validate(document: dict[str, Any]) -> dict[str, Any]:
    doc = json_copy(document)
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
