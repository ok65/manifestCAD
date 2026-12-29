"""Apply a fixed-depth additive or subtractive extrusion."""


def extrusion_tool(profile, depth, direction, *, profile_id=None):
    """Sweep every closed region before combining the tool with the body."""
    from build123d import extrude

    if direction not in ("forward", "reverse"):
        raise ValueError("Unsupported extrusion direction")
    if type(depth) not in (int, float) or depth <= 0:
        raise ValueError("Extrusion depth must be positive")
    label = "sketch" if profile_id is None else f"sketch {profile_id!r}"
    if profile.open_edges:
        raise ValueError(f"Cannot extrude {label} with open edges")
    if not profile.faces:
        raise ValueError(f"Cannot extrude empty {label}")
    # Line drawing order may reverse a face's normal. Use the sketch normal for all.
    return extrude(
        list(profile.faces),
        amount=-depth if direction == "reverse" else depth,
        dir=profile.plane.z_dir,
    )


def extrude_profile(parameters, profiles, solid):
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
    depth = parameters["depth"]
    profile_id = parameters["profile"]
    if profile_id not in profiles:
        raise ValueError(f"Expected an earlier enabled sketch, got {profile_id!r}")
    tool = extrusion_tool(profiles[profile_id], depth, direction, profile_id=profile_id)
    if mode == "subtract":
        result = solid - tool
    else:
        result = tool if solid is None else solid + tool
    solids = result.solids()
    if not solids:
        raise ValueError("This cut would remove the entire solid. Reduce the depth or change the sketch.")
    if len(solids) > 1:
        if mode == "subtract":
            raise ValueError(
                "This cut would split the solid into two or more pieces, leaving floating solids. "
                "Reduce the depth or adjust the sketch to keep the part connected."
            )
        raise ValueError("The extrusion must form one solid. Make sure all regions are connected.")
    return result
