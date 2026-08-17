from dataclasses import dataclass, field


@dataclass(frozen=True)
class Bounds2D:
    """Axis-aligned bounds in the XY plane."""

    min_x: float
    max_x: float
    min_y: float
    max_y: float

    @property
    def center_x(self) -> float:
        return (self.min_x + self.max_x) / 2

    @property
    def center_y(self) -> float:
        return (self.min_y + self.max_y) / 2


@dataclass(frozen=True)
class Plane:
    a: float
    b: float
    c: float
    d: float


@dataclass
class Brush:
    planes: list[Plane] = field(default_factory=list)
    material: str = "_emptyname"


def create_box_brush(
    min_x: float,
    min_y: float,
    min_z: float,
    max_x: float,
    max_y: float,
    max_z: float,
    material: str = "_emptyname",
) -> Brush:
    """
    Creates an axis-aligned convex brush using Doom 3 brushDef3 planes.
    """

    if min_x >= max_x:
        raise ValueError("min_x must be smaller than max_x")

    if min_y >= max_y:
        raise ValueError("min_y must be smaller than max_y")

    if min_z >= max_z:
        raise ValueError("min_z must be smaller than max_z")

    return Brush(
        material=material,
        planes=[
            Plane(0, 0, -1, min_z),
            Plane(0, 0, 1, -max_z),

            Plane(0, -1, 0, min_y),
            Plane(0, 1, 0, -max_y),

            Plane(-1, 0, 0, min_x),
            Plane(1, 0, 0, -max_x),
        ],
    )
