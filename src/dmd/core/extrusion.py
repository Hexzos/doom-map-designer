from dataclasses import dataclass

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)


@dataclass(frozen=True)
class ExtrusionDefinition:
    """Parameters used to extrude an XY footprint into a hollow shell."""

    base_z: float
    height: float
    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS
