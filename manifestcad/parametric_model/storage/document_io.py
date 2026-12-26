"""Encode, decode and atomically publish model documents."""
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ..document.document_error import DocumentError
from ..document.validation import validate
from .file_conflict_error import FileConflictError


def encode(doc: dict[str, Any]) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def parse_json(raw: str | bytes) -> Any:
    """Read a document or a parameter object with the same duplicate-key policy."""
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise DocumentError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(raw, object_pairs_hook=unique_keys)


def decode(raw: bytes) -> dict[str, Any]:
    try:
        return validate(parse_json(raw))
    except (ValueError, UnicodeError) as exc:
        raise DocumentError(f"Invalid document: {exc}") from exc


def check_disk(path: Path, expected: bytes | None) -> None:
    try:
        current = path.read_bytes()
    except FileNotFoundError as exc:
        raise FileConflictError(f"Backing file disappeared: {path}") from exc
    if current != expected:
        raise FileConflictError(f"Backing file was changed externally: {path}; reload before editing")


def atomic_write(path: Path, data: bytes, *, create: bool) -> None:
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
