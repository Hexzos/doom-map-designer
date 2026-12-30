from dataclasses import dataclass, field

from dmd.core.config import DEFAULT_WALL_THICKNESS
from dmd.core.footprint import Edge2D
from dmd.core.geometry import Brush
from dmd.core.shell import SurfaceRole


@dataclass
class Wall:
    """A vertical structural section associated with an arbitrary XY edge."""

    edge: Edge2D
    thickness: float = DEFAULT_WALL_THICKNESS
    brushes: list[Brush] = field(default_factory=list)
    role: SurfaceRole = field(default=SurfaceRole.WALL, init=False)
