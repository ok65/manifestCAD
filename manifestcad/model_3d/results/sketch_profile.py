"""Transient build output. Native geometry never enters the JSON document."""
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from build123d import Edge


@dataclass(frozen=True)
class SketchProfile:
    plane: Any
    faces: tuple[Any, ...]
    open_edges: tuple["Edge", ...] = ()
    solved_geometry: list[dict] | None = None
