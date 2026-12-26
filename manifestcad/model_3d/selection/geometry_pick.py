"""A pick on the currently displayed solid, valid for one build only."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from build123d import Edge, Face, Vertex


@dataclass(frozen=True)
class GeometryPick:
    """The body-producing operation ID and the actual geometry under the pointer."""

    solid_id: str | None
    kind: Literal["face", "edge", "vertex"]
    shape: Face | Edge | Vertex

    @classmethod
    def from_native(cls, solid_id, shape) -> GeometryPick:
        """Wrap the selected subshape without copying or indexing the model."""
        from build123d import Edge, Face, Vertex
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX

        kind = shape.ShapeType()
        if kind == TopAbs_FACE:
            return cls(solid_id, "face", Face.cast(shape))
        if kind == TopAbs_EDGE:
            return cls(solid_id, "edge", Edge.cast(shape))
        if kind == TopAbs_VERTEX:
            return cls(solid_id, "vertex", Vertex.cast(shape))
        raise ValueError(f"Unexpected pick type: {kind}")
