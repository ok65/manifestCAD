"""The document's interface to an optional geometry backend."""
from typing import Any, Protocol, TypeVar

T = TypeVar("T", covariant=True)


class GeometryGenerator(Protocol[T]):
    def generate(self, document: dict[str, Any]) -> T:
        """Generate geometry from a detached document containing active operations."""
        ...
