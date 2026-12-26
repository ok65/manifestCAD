"""Apply a fixed-depth additive or subtractive extrusion."""


def extrude_profile(parameters, profiles, solid):
    from build123d import extrude

    if parameters.get("extent", "fixed") != "fixed":
        raise ValueError("Only fixed-depth extrusions are supported")
    if "target" in parameters:
        raise ValueError("Extrusions implicitly target the current single body")
    mode = parameters["mode"]
    if mode not in ("add", "subtract"):
        raise ValueError("Unsupported extrusion mode")
    if mode == "subtract" and solid is None:
        raise ValueError("No solid to cut")
    direction = parameters.get("direction", "forward")
    if direction not in ("forward", "reverse"):
        raise ValueError("Unsupported extrusion direction")
    depth = parameters["depth"]
    if type(depth) not in (int, float) or depth <= 0:
        raise ValueError("Extrusion depth must be positive")
    profile_id = parameters["profile"]
    if profile_id not in profiles:
        raise ValueError(f"Expected an earlier enabled sketch, got {profile_id!r}")
    profile = profiles[profile_id]
    if profile.open_edges:
        raise ValueError(f"Cannot extrude sketch {profile_id!r} with open edges")
    if not profile.faces:
        raise ValueError(f"Cannot extrude empty sketch {profile_id!r}")
    # Line drawing order may reverse a face's normal. Use the sketch normal for all.
    tool = extrude(
        list(profile.faces),
        amount=-depth if direction == "reverse" else depth,
        dir=profile.plane.z_dir,
    )
    if mode == "subtract":
        result = solid - tool
    else:
        result = tool if solid is None else solid + tool
    if len(result.solids()) != 1:
        raise ValueError("Exactly one solid is required after extrusion")
    return result
