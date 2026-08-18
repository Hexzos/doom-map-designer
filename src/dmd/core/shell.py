from dataclasses import dataclass, field
from enum import Enum

from dmd.core.geometry import Brush


class SurfaceRole(Enum):
    FLOOR = "floor"
    WALL = "wall"
    CEILING = "ceiling"
    STRUCTURAL_SOLID = "structural_solid"


@dataclass
class StructuralShell:
    """Brush groups forming the hollow structure of an extruded area."""

    floor_brushes: list[Brush] = field(default_factory=list)
    wall_brushes: list[Brush] = field(default_factory=list)
    ceiling_brushes: list[Brush] = field(default_factory=list)

    def generate_brushes(self) -> list[Brush]:
        return [
            *self.floor_brushes,
            *self.ceiling_brushes,
            *self.wall_brushes,
        ]

    def all_brushes(self) -> list[Brush]:
        return self.generate_brushes()
