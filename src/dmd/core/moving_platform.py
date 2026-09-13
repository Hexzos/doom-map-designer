"""M8.4.5 moving-platform semantics, analytical travel, and static preview."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isclose, isfinite, sqrt

from dmd.core.geometry import Brush, create_convex_prism_brush
from dmd.core.vertical_connector import ConnectorStop, VerticalConnector, VerticalConnectorType


PLATFORM_TOLERANCE = 1e-6


class MovingPlatformError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


class TravelPathMode(str, Enum):
    LINEAR_SEGMENTS = "LINEAR_SEGMENTS"


def _positive(value, code: str, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
        raise MovingPlatformError(code, f"{name} must be a positive finite value")
    return float(value)


def _aligned(value: float, grid: float) -> bool:
    return isclose(value / grid, round(value / grid), abs_tol=PLATFORM_TOLERANCE)


@dataclass(frozen=True)
class MovingPlatform:
    """Rectangular platform; position anchor Z is its walkable top plane."""

    width: float
    depth: float
    thickness: float
    material: str = "_emptyname"

    def __post_init__(self):
        object.__setattr__(self, "width", _positive(self.width, "PLATFORM_INVALID_WIDTH", "width"))
        object.__setattr__(self, "depth", _positive(self.depth, "PLATFORM_INVALID_DEPTH", "depth"))
        object.__setattr__(self, "thickness", _positive(self.thickness, "PLATFORM_INVALID_THICKNESS", "thickness"))

    def brush_at(self, x: float, y: float, top_z: float) -> Brush:
        half_width, half_depth = self.width / 2, self.depth / 2
        footprint = [(x-half_width, y-half_depth), (x+half_width, y-half_depth),
                     (x+half_width, y+half_depth), (x-half_width, y+half_depth)]
        return create_convex_prism_brush(footprint, top_z-self.thickness, top_z, self.material)


@dataclass(frozen=True)
class TravelSegment:
    source: ConnectorStop
    target: ConnectorStop

    @property
    def vector(self) -> tuple[float, float, float]:
        a, b = self.source.anchor, self.target.anchor
        return b.x-a.x, b.y-a.y, b.z-a.z

    @property
    def distance(self) -> float:
        dx, dy, dz = self.vector
        return sqrt(dx*dx + dy*dy + dz*dz)

    @property
    def vertical_delta(self) -> float: return self.vector[2]

    @property
    def horizontal_distance(self) -> float: return hypot(*self.vector[:2])

    @property
    def is_vertical(self) -> bool:
        dx, dy, dz = self.vector
        return isclose(dx, 0, abs_tol=PLATFORM_TOLERANCE) and isclose(dy, 0, abs_tol=PLATFORM_TOLERANCE) and not isclose(dz, 0, abs_tol=PLATFORM_TOLERANCE)


@dataclass(frozen=True)
class SweptVolume:
    min_x: float
    max_x: float
    min_y: float
    max_y: float
    min_z: float
    max_z: float


@dataclass(frozen=True)
class MovingPlatformConnector:
    connector: VerticalConnector
    platform: MovingPlatform
    preview_position_id: str
    path_mode: TravelPathMode = TravelPathMode.LINEAR_SEGMENTS

    def __post_init__(self):
        if self.connector.connector_type is not VerticalConnectorType.MOVING_PLATFORM:
            raise MovingPlatformError("PLATFORM_INVALID_CONNECTOR_TYPE", "connector type must be MOVING_PLATFORM")
        if len(self.connector.stops) < 2:
            raise MovingPlatformError("PLATFORM_TOO_FEW_POSITIONS", "a MovingPlatform requires at least two positions")
        if not isinstance(self.path_mode, TravelPathMode):
            raise MovingPlatformError("PLATFORM_UNSUPPORTED_TRAVEL_MODE", "only linear segments are supported")
        coordinates = [(s.anchor.x, s.anchor.y, s.anchor.z) for s in self.connector.stops]
        if len(coordinates) != len(set(coordinates)):
            raise MovingPlatformError("PLATFORM_DUPLICATE_POSITION", "positions must have unique XYZ coordinates")
        if any(segment.distance <= PLATFORM_TOLERANCE for segment in self.segments):
            raise MovingPlatformError("PLATFORM_ZERO_TRAVEL", "travel segments must have non-zero length")
        if self.preview_position_id not in {stop.id for stop in self.connector.stops}:
            raise MovingPlatformError("PLATFORM_INVALID_PREVIEW_POSITION", "preview must reference a platform position")

    @property
    def id(self): return self.connector.id

    @property
    def positions(self) -> tuple[ConnectorStop, ...]: return self.connector.stops

    @property
    def segments(self) -> tuple[TravelSegment, ...]:
        return tuple(TravelSegment(source, target) for source, target in zip(self.positions, self.positions[1:]))

    @property
    def travel_vectors(self): return tuple(segment.vector for segment in self.segments)

    @property
    def travel_distances(self): return tuple(segment.distance for segment in self.segments)

    @property
    def vertical_deltas(self): return tuple(segment.vertical_delta for segment in self.segments)

    @property
    def horizontal_distances(self): return tuple(segment.horizontal_distance for segment in self.segments)

    @property
    def travel_vector(self): return self.segments[0].vector

    @property
    def travel_distance(self): return self.segments[0].distance

    @property
    def vertical_delta(self): return self.segments[0].vertical_delta

    @property
    def horizontal_distance(self): return self.segments[0].horizontal_distance

    @property
    def vertical_travel(self): return all(segment.is_vertical for segment in self.segments)

    @property
    def preview_position(self):
        return next(stop for stop in self.positions if stop.id == self.preview_position_id)

    @property
    def platform_top_z(self): return self.preview_position.anchor.z

    @property
    def platform_bottom_z(self): return self.platform_top_z - self.platform.thickness

    @property
    def swept_volume(self) -> SweptVolume:
        xs = [stop.anchor.x for stop in self.positions]
        ys = [stop.anchor.y for stop in self.positions]
        zs = [stop.anchor.z for stop in self.positions]
        return SweptVolume(min(xs)-self.platform.width/2, max(xs)+self.platform.width/2,
                           min(ys)-self.platform.depth/2, max(ys)+self.platform.depth/2,
                           min(zs)-self.platform.thickness, max(zs))

    def _grid_compatible(self, grid: float) -> bool:
        values = (self.platform.width, self.platform.depth, self.platform.thickness,
                  *(coordinate for stop in self.positions for coordinate in
                    (stop.anchor.x, stop.anchor.y, stop.anchor.z)),
                  *(component for segment in self.segments for component in segment.vector))
        return all(_aligned(value, grid) for value in values)

    @property
    def aligned_to_16(self): return self._grid_compatible(16)

    @property
    def aligned_to_8(self): return self._grid_compatible(8)

    @property
    def warnings(self):
        values = (self.platform.width, self.platform.depth, self.platform.thickness,
                  *(abs(component) for vector in self.travel_vectors for component in vector if component))
        return (("PLATFORM_FINE_PRECISION",) if any(0 < value <= 4 for value in values) else ())

    def generate_platform_brushes(self) -> list[Brush]:
        anchor = self.preview_position.anchor
        return [self.platform.brush_at(anchor.x, anchor.y, anchor.z)]

    def generate_brushes(self) -> list[Brush]:
        # SweptVolume intentionally remains analytical and is never exported.
        return self.generate_platform_brushes()
