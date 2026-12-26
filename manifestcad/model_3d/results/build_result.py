"""Disposable geometry and references produced by one evaluation."""
from dataclasses import dataclass
from typing import Any

from .sketch_profile import SketchProfile


@dataclass(frozen=True)
class BuildResult:
    solid: Any | None
    solid_id: str | None
    profiles: dict[str, SketchProfile]
    reference_planes: dict[tuple[str, str], Any]
