"""Resolve sketch planes from datums and earlier feature references."""


def resolve_plane(ref, references):
    from build123d import Plane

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
