"""Transient build output. Native geometry never enters the JSON document."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SketchProfile:
    plane: Any
    faces: tuple[Any, ...]
