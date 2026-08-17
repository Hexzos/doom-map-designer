from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from dmd.core.connection import Connection


@dataclass(frozen=True)
class Point3D:
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class Vector3D:
    x: float
    y: float
    z: float


@dataclass
class Connector:
    """Logical world-space interface where architecture may connect."""

    id: str
    owner: Any = field(repr=False, compare=False)
    position: Point3D
    normal: Vector3D
    width: float
    height: float
    endpoint_role: str | None = None
    connection: "Connection | None" = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Connector dimensions must be greater than zero")
        axis_components = [abs(self.normal.x), abs(self.normal.y), abs(self.normal.z)]
        if axis_components.count(1) != 1 or axis_components.count(0) != 2:
            raise ValueError("Connector normal must be an axis-aligned unit vector")

    @property
    def is_connected(self) -> bool:
        return self.connection is not None
