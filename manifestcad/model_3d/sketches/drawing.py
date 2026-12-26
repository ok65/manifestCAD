"""Sketch drawing and snapping in local XY coordinates."""
from math import dist


def make_entity(tool: str, mode: str, start: tuple[float, float], end: tuple[float, float]) -> dict:
    """Build the geometry for a drag, including zero-size previews."""
    if tool == "line":
        return {"type": "line", "start": list(start), "end": list(end)}
    if tool not in ("circle", "square"):
        raise ValueError(f"Unsupported drawing tool: {tool}")
    if tool == "circle" and mode == "centred":
        return {"type": "circle", "centre": list(start), "radius": dist(start, end)}

    x, y = start
    dx, dy = end[0] - x, end[1] - y
    half_side = max(abs(dx), abs(dy))
    if mode == "corner":
        half_side /= 2
        x += -half_side if dx < 0 else half_side
        y += -half_side if dy < 0 else half_side
    elif mode != "centred":
        raise ValueError(f"Unsupported drawing mode: {mode}")

    if tool == "circle":
        return {"type": "circle", "centre": [x, y], "radius": half_side}
    return {"type": "rectangle", "centre": [x, y], "width": 2 * half_side, "height": 2 * half_side}


def sketch_nodes(geometry) -> list[tuple[float, float]]:
    """Return unique snap points in drawing order, including construction geometry."""
    nodes = []
    for entity in geometry:
        kind = entity["type"]
        if kind in ("line", "arc"):
            nodes.append(tuple(entity["start"]))
            if kind == "arc":
                nodes.append(tuple(entity["mid"]))
            nodes.append(tuple(entity["end"]))
        elif kind in ("rectangle", "circle"):
            x, y = entity["centre"]
            nodes.append((x, y))
            if kind == "rectangle":
                half_width = entity["width"] / 2
                half_height = entity["height"] / 2
                for cx in (x - half_width, x + half_width):
                    for cy in (y - half_height, y + half_height):
                        nodes.append((cx, cy))
    return list(dict.fromkeys(nodes))
