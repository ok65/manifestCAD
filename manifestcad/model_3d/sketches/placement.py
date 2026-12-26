"""Resolve sketch planes from datums and earlier feature references."""
from math import isfinite

TOLERANCE = 1e-6


def coincident_plane(feature_id: str, face) -> dict:
    """Capture an oriented plane in document coordinates without a face index."""
    from build123d import Face, Vector

    if not isinstance(feature_id, str) or not feature_id.strip():
        raise ValueError("Expected a supporting feature ID")
    if not isinstance(face, Face) or not face.is_planar:
        raise ValueError("A coincident sketch requires a planar face")

    normal = face.normal_at().normalized()
    # Project the world origin and an axis so trimming the face won't move the grid.
    origin = normal * normal.dot(face.center())
    axis = Vector(1, 0, 0) if abs(normal.X) < 0.999999 else Vector(0, 1, 0)
    x_dir = (axis - normal * axis.dot(normal)).normalized()
    return {
        "type": "coincident", "feature": feature_id,
        "origin": list(origin), "normal": list(normal), "x_dir": list(x_dir),
    }


def _vector(values):
    from build123d import Vector

    if not isinstance(values, list) or len(values) != 3 or not all(
        type(value) in (int, float) and isfinite(value) for value in values
    ):
        raise ValueError("Expected three finite coordinates for a coincident plane")
    return Vector(*values)


def _resolve_coincident(ref, supports):
    from build123d import Plane

    if set(ref) != {"type", "feature", "origin", "normal", "x_dir"}:
        raise ValueError("Invalid coincident plane reference")
    feature = ref["feature"]
    if not isinstance(feature, str) or feature not in supports:
        raise ValueError(f"Expected an earlier enabled solid feature, got {feature!r}")
    origin = _vector(ref["origin"])
    normal = _vector(ref["normal"])
    x_dir = _vector(ref["x_dir"])
    if (abs(normal.length - 1) > TOLERANCE or abs(x_dir.length - 1) > TOLERANCE
            or abs(normal.dot(x_dir)) > TOLERANCE):
        raise ValueError("Expected perpendicular unit axes for a coincident plane")
    for point, direction in supports[feature]:
        if ((normal - direction).length <= TOLERANCE
                and abs((origin - point).dot(direction)) <= TOLERANCE):
            return Plane(origin=origin, x_dir=x_dir, z_dir=normal)
    raise ValueError(f"Coincident plane moved or no longer exists on {feature!r}")


def resolve_plane(ref, references, supports=None):
    from build123d import Plane

    if ref.get("type") == "coincident":
        return _resolve_coincident(ref, supports or {})
    if set(ref) == {"type", "name"} and ref["type"] == "datum":
        name = ref["name"]
        if name not in ("XY", "XZ", "YZ"):
            raise ValueError(f"Unknown datum plane: {name}")
        return {"XY": Plane.XY, "XZ": Plane.XZ, "YZ": Plane.YZ}[name]
    if set(ref) != {"feature", "entity"}:
        raise ValueError("Expected a datum or feature plane reference")
    key = (ref["feature"], ref["entity"])
    if key not in references:
        raise ValueError(f"Expected an earlier enabled box top, got {key}")
    return references[key]
