"""Evaluate the ordered operations of a document snapshot in a single-body build."""
from typing import Any

from ..features.box import make_box
from ..features.extrusion import extrude_profile
from ..results.build_result import BuildResult
from ..results.sketch_profile import SketchProfile
from ..sketches.placement import resolve_plane
from .geometry_error import GeometryError


class Build123dGenerator:
    def generate(self, document: dict[str, Any]) -> Any:
        """Legacy solid-only output for ParametricModel.output_model()."""
        return self.build(document).solid

    def build(self, document: dict[str, Any]) -> BuildResult:
        """Evaluate an active document, retaining profiles even before the first solid."""
        from ..sketches.profile_builder import build_profile

        solid = None
        solid_id = None
        references = {}
        profiles: dict[str, SketchProfile] = {}
        for op in document["operations"]:
            if not op["enabled"]:
                continue
            p = op["parameters"]
            kind = op["type"]
            op_id = op["id"]
            try:
                if kind == "box":
                    if solid is not None:
                        raise ValueError("Only one solid body is supported")
                    solid, top = make_box(p)
                    references[op_id, "face_top"] = top
                elif kind == "sketch":
                    plane = resolve_plane(p["plane"], references)
                    profiles[op_id] = build_profile(p, plane)
                    continue
                elif kind == "extrude":
                    solid = extrude_profile(p, profiles, solid)
                else:
                    raise ValueError(f"Unsupported operation type: {kind}")
                solid_id = op_id
                if not solid.is_valid:
                    raise ValueError("Invalid generated solid")
            except Exception as exc:
                raise GeometryError(f"{op['name']} ({op_id}): {exc}") from exc
        return BuildResult(solid, solid_id, profiles, references)
