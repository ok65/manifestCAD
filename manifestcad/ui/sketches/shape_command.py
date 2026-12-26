"""Placement choices for a shape on the sketch wheel."""
from functools import partial


class ShapeCommand:
    """Release on the tool for its previous mode, or drag further to pick one."""

    def __init__(self, activate, tool):
        self._activate = partial(activate, tool)
        self.choices = {
            "Centred": partial(self._activate, "centred"),
            "Corner to corner": partial(self._activate, "corner"),
        }

    def __call__(self):
        self._activate()
