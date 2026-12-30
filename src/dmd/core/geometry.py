from dataclasses import dataclass, field
from math import cos, isfinite, radians, sin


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
    def __deepcopy__(self, memo):
        # All coefficients are immutable. Owners still copy their plane lists.
        return self

    a: float
    b: float
    c: float
    d: float


@dataclass(frozen=True)
class SurfaceState:
    """Editor representation of one authoritative brushDef3 face surface."""

    material: str = "_emptyname"
    shift_u: float = 0.0
    shift_v: float = 0.0
    scale_u: float = 0.125
    scale_v: float = 0.125
    rotation: float = 0.0
    mapping_mode: str = "BRUSH_PRIMITIVE"
    provenance: str = "DEFAULT"

    def __deepcopy__(self, memo):
        # Frozen scalar fields can be shared between document snapshots.
        return self

    def validate(self) -> None:
        if not isinstance(self.material, str) or not self.material.strip() or any(c in self.material for c in '\r\n"'):
            raise ValueError("MATERIAL_REFERENCE_EMPTY")
        values = (self.shift_u, self.shift_v, self.scale_u, self.scale_v, self.rotation)
        if not all(isfinite(float(value)) for value in values):
            raise ValueError("INVALID_SURFACE_MAPPING")
        if abs(self.scale_u) <= 1e-12 or abs(self.scale_v) <= 1e-12:
            raise ValueError("INVALID_SURFACE_SCALE")

    def texture_matrix(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """Return the native brushDef3 2x3 projection matrix."""
        self.validate()
        angle = radians(self.rotation)
        c, s = cos(angle), sin(angle)
        return ((self.scale_u * c, -self.scale_v * s, self.shift_u),
                (self.scale_u * s, self.scale_v * c, self.shift_v))


@dataclass
class Brush:
    planes: list[Plane] = field(default_factory=list)
    material: str = "_emptyname"
    surfaces: list[SurfaceState] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.surfaces:
            self.surfaces = [SurfaceState(material=self.material) for _ in self.planes]
        elif len(self.surfaces) != len(self.planes):
            raise ValueError("SURFACE_PLANE_COUNT_MISMATCH")
        else:
            self.surfaces = list(self.surfaces)
        for surface in self.surfaces:
            surface.validate()
        # Compatibility value for legacy consumers; faces remain authoritative.
        if self.surfaces and all(value.material == self.surfaces[0].material for value in self.surfaces):
            self.material = self.surfaces[0].material

    def surface(self, face_index: int) -> SurfaceState:
        return self.surfaces[face_index]

    def with_surfaces(self, surfaces: list[SurfaceState]) -> "Brush":
        return Brush(list(self.planes), surfaces[0].material if surfaces else self.material, surfaces)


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


def profile_prism(points,minimum,maximum,material,axis):
    brush=create_convex_prism_brush(points,minimum,maximum,material)
    if axis=="Z":return brush
    planes=[]
    for plane in brush.planes:
        if axis=="X":planes.append(Plane(plane.c,plane.a,plane.b,plane.d))
        else:planes.append(Plane(plane.a,plane.c,plane.b,plane.d))
    return Brush(planes,brush.material,list(brush.surfaces))
