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

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def depth(self) -> float:
        return self.max_y - self.min_y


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


def create_convex_prism_brush(
    points: list[tuple[float, float]],
    min_z: float,
    max_z: float,
    material: str = "_emptyname",
) -> Brush:
    """Create a convex vertical prism from a CCW or clockwise polygon."""
    from math import hypot

    if len(points) < 3 or min_z >= max_z:
        raise ValueError("Convex prism requires a polygon and positive height")
    signed_area = sum(
        a[0] * b[1] - b[0] * a[1]
        for a, b in zip(points, points[1:] + points[:1])
    ) / 2
    if signed_area < 0:
        points = list(reversed(points))

    planes = [Plane(0, 0, -1, min_z), Plane(0, 0, 1, -max_z)]
    for start, end in zip(points, points[1:] + points[:1]):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = hypot(dx, dy)
        if length <= 1e-9:
            raise ValueError("Convex prism contains a zero-length edge")
        a, b = dy / length, -dx / length
        planes.append(Plane(a, b, 0, -(a * start[0] + b * start[1])))
    return Brush(planes=planes, material=material)
