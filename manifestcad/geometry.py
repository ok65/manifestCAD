"""Transient build output. Native geometry never enters the JSON document."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SketchProfile:
    plane: Any
    faces: tuple[Any, ...]


@dataclass(frozen=True)
class BuildResult:
    solid: Any | None
    solid_id: str | None
    profiles: dict[str, SketchProfile]
    reference_planes: dict[tuple[str, str], Any]
