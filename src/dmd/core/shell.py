from dataclasses import dataclass, field
from enum import Enum

from dmd.core.geometry import Brush


class SurfaceRole(Enum):
    FLOOR = "floor"
    WALL = "wall"
    CEILING = "ceiling"
    STRUCTURAL_SOLID = "structural_solid"


@dataclass(frozen=True)
class WallBrushProvenance:
    room_id: str
    wall_index: int
    source_boundary_path: str | None
    source_segment_id: str | None
    source_t0: float | None = None
    source_t1: float | None = None


@dataclass
class StructuralShell:
    """Brush groups forming the hollow structure of an extruded area."""

    floor_brushes: list[Brush] = field(default_factory=list)
    wall_brushes: list[Brush] = field(default_factory=list)
    ceiling_brushes: list[Brush] = field(default_factory=list)
    wall_provenance: list[WallBrushProvenance] = field(default_factory=list)

    def generate_brushes(self) -> list[Brush]:
        return [
            *self.floor_brushes,
            *self.ceiling_brushes,
            *self.wall_brushes,
        ]

    def all_brushes(self) -> list[Brush]:
        return self.generate_brushes()
