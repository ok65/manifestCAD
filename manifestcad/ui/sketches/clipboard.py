"""Copy local sketch entities and the relationships internal to the selection."""
from copy import deepcopy
from math import dist

from ...model_3d.sketches.constraints import points


class SketchClipboard:
    def __init__(self):
        self._entities = []
        self._links = []

    def copy(self, geometry, constraints, indices):
        """Capture a detached selection in document order, using local indices."""
        selected = set(indices)
        if not selected or any(type(i) is not int or not 0 <= i < len(geometry)
                               or "source" in geometry[i] for i in selected):
            raise ValueError("Select geometry in the current sketch.")

        remap = {old: new for new, old in enumerate(sorted(selected))}
        entities = [deepcopy(geometry[i]) for i in remap]
        for entity in entities:
            entity.pop("id", None)
        links = []
        for item in constraints:
            # Saved model selectors are dictionaries, bound ones are indices
            # beyond the local geometry. Neither belongs in a new sketch.
            if all(type(i) is int and i in remap for i, _ in item["refs"]):
                links.append({**item, "refs": [[remap[i], part] for i, part in item["refs"]]})
        self._entities, self._links = entities, deepcopy(links)

    def spacing(self, pixel):
        """Leave room for an entire loop so the copy can still form a profile."""
        left, right = float("inf"), -float("inf")
        for entity in self._entities:
            nodes = points(entity)
            if entity["type"] in ("arc", "circle"):
                x, y = nodes["centre"]
                r = entity["radius"] if entity["type"] == "circle" else dist((x, y), entity["start"])
                left, right = min(left, x-r), max(right, x+r)
            else:
                for x, _ in nodes.values():
                    left, right = min(left, x), max(right, x)
        return max(32*pixel, right-left+12*pixel)

    def paste(self, base, offset):
        """Return fresh, translated entities and links for PartSession.add_entities."""
        if not self._entities:
            raise ValueError("Copy sketch geometry first.")
        dx, dy = offset
        entities = deepcopy(self._entities)
        links = deepcopy(self._links)
        # Only positions translate. Radii, lengths and pick axes stay invariant.
        for entity in entities:
            for key in ("start", "mid", "end", "centre"):
                if key in entity:
                    x, y = entity[key]
                    entity[key] = [x+dx, y+dy]
        for item in links:
            item["refs"] = [[i+base, part] for i, part in item["refs"]]
            if item["type"] == "fix":
                x, y = item["point"]
                item["point"] = [x+dx, y+dy]
        return entities, links
