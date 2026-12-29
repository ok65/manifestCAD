"""Read-only selection snapshot for UI commands."""
from dataclasses import dataclass

from ...model_3d import GeometryPick


@dataclass(frozen=True)
class SelectionState:
    """Moving the pointer changes hover independently of the committed selection."""

    hovered: GeometryPick | None = None
    selected: tuple[GeometryPick, ...] = ()
    hovered_profile: str | None = None
    selected_profile: str | None = None
