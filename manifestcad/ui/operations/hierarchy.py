"""Project ordered model history into the operation tree without editing it."""


def operation_rows(operations: list[dict], cursor: int) -> list[tuple[dict, int, bool]]:
    """Return (operation, depth, inactive) rows for the full history.

    A suppressed or rolled-back extrusion still owns its sketch. Use the original
    timeline indices for dimming, even when a sketch moves below its consumer.
    """
    available = {}
    children = {}
    for index, op in enumerate(operations):
        if op["type"] == "sketch":
            available[op["id"]] = index
        elif op["type"] == "extrude" and isinstance(op.get("parameters"), dict):
            profile = op["parameters"].get("profile")
            # Claim only an earlier sketch, once, even in legacy shared-profile files.
            if isinstance(profile, str) and profile in available:
                children[index] = available.pop(profile)

    consumed = set(children.values())
    rows = []
    for index, op in enumerate(operations):
        if index in consumed:
            continue
        rows.append((op, 0, index >= cursor or not op["enabled"]))
        if index in children:
            child_index = children[index]
            sketch = operations[child_index]
            rows.append((sketch, 1, child_index >= cursor or not sketch["enabled"]))
    return rows
