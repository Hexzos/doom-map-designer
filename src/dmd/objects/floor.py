from dataclasses import dataclass, field

from dmd.core.config import DEFAULT_FLOOR_THICKNESS
from dmd.core.geometry import Brush
from dmd.core.shell import SurfaceRole


@dataclass
class Floor:
    thickness: float = DEFAULT_FLOOR_THICKNESS
    brushes: list[Brush] = field(default_factory=list)
    role: SurfaceRole = field(default=SurfaceRole.FLOOR, init=False)
