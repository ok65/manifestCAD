"""Upgrade stored sketch boxes to editable, constrained line loops."""
from uuid import uuid4

from .constraints import points
from .drawing import make_entity, shape_lines


def _centre_handle(geometry, links, corners, indices):
    # Line midpoints are internal solver nodes, not legal operands for a fix
    # or a dimension. Two equal collinear guides expose a real centre handle.
    first = len(geometry)
    centre = corners["centre"]
    for start, end in ((corners["bl"], centre), (centre, corners["tr"])):
        line = make_entity("line", "corner", start, end)
        geometry.append({**line, "id": uuid4().hex, "construction": True})
    handle = [first, "end"]
    links.extend([
        {"type": "coincident", "refs": [[indices[0], "start"], [first, "start"]]},
        {"type": "coincident", "refs": [[first+1, "end"], [indices[2], "start"]]},
        {"type": "coincident", "refs": [handle, [first+1, "start"]]},
        {"type": "collinear", "refs": [[first, "body"], [first+1, "body"]]},
        {"type": "equal", "refs": [[first, "body"], [first+1, "body"]]},
    ])
    return handle


def expand_rectangles(geometry, constraints):
    """Return local geometry and links, keeping other entity indices stable."""
    output = list(geometry)
    links = []
    replacements = {}
    centres = {i for item in constraints for i, part in item["refs"]
               if isinstance(i, int) and part == "centre"}
    for index, entity in enumerate(geometry):
        if entity["type"] != "rectangle" or "source" in entity:
            continue
        corners = points(entity)
        tool = "square" if entity["width"] == entity["height"] else "rectangle"
        edges, relations = shape_lines(tool, "corner", corners["bl"], corners["tr"])
        # The bottom side inherits the old slot and identity. Append the rest
        # so references to neighbouring geometry need no reindexing.
        indices = [index, *range(len(output), len(output)+3)]
        for edge in edges:
            edge["id"] = uuid4().hex
            if "construction" in entity:
                edge["construction"] = entity["construction"]
        if "id" in entity:
            edges[0]["id"] = entity["id"]
        output[index] = edges[0]
        output.extend(edges[1:])
        for item in relations:
            item["refs"] = [[indices[i], part] for i, part in item["refs"]]
        links.extend(relations)
        # Each side starts at its corresponding corner in counterclockwise order.
        for i, side, corner in zip(indices, ("bottom", "right", "top", "left"),
                                   ("bl", "br", "tr", "tl")):
            replacements[index, side] = [i, "body"]
            replacements[index, corner] = [i, "start"]
        if index in centres:
            replacements[index, "centre"] = _centre_handle(output, links, corners, indices)

    remapped = []
    for item in constraints:
        refs = []
        for i, part in item["refs"]:
            # Stored model references use selector dictionaries rather than indices.
            ref = replacements.get((i, part), [i, part]) if isinstance(i, int) else [i, part]
            refs.append(ref)
        remapped.append({**item, "refs": refs})
    return output, remapped + links
