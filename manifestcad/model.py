"""Compatibility imports for the original model module."""
from .parametric_model import (
    SCHEMA_VERSION,
    DocumentError,
    FileConflictError,
    GeometryGenerator,
    ParametricModel,
)

__all__ = [
    "ParametricModel",
    "GeometryGenerator",
    "DocumentError",
    "FileConflictError",
    "SCHEMA_VERSION",
]
