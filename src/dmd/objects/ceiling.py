from dataclasses import dataclass, field

from dmd.core.config import DEFAULT_CEILING_THICKNESS
from dmd.core.geometry import Brush
from dmd.core.shell import SurfaceRole


@dataclass
class Ceiling:
    thickness: float = DEFAULT_CEILING_THICKNESS
    brushes: list[Brush] = field(default_factory=list)
    role: SurfaceRole = field(default=SurfaceRole.CEILING, init=False)
