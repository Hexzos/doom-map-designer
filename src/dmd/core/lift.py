"""M8.4.4 static lift/shaft semantics and convex preview geometry."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose, isfinite

from dmd.core.geometry import Brush, create_convex_prism_brush
from dmd.core.vertical_connector import ConnectorStop, VerticalConnector, VerticalConnectorType


LIFT_TOLERANCE = 1e-6


class LiftError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


class LiftTravelResolution(str, Enum):
    EXPLICIT_STOPS = "EXPLICIT_STOPS"
    SCRIPTED_UNRESOLVED = "SCRIPTED_UNRESOLVED"
    CUSTOM_EXTERNAL = "CUSTOM_EXTERNAL"


def _positive(value, code: str, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
        raise LiftError(code, f"{name} must be a positive finite value")
    return float(value)


def _nonnegative(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
        raise LiftError("LIFT_INVALID_CLEARANCE", f"{name} must be a non-negative finite value")
    return float(value)


def _finite(value, code: str, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise LiftError(code, f"{name} must be finite")
    return float(value)


def _aligned(value: float, grid: float) -> bool:
    return isclose(value / grid, round(value / grid), abs_tol=LIFT_TOLERANCE)


@dataclass(frozen=True)
class LiftClearance:
    left: float
    right: float
    front: float
    back: float
    above: float = 0
    below: float = 0

    def __post_init__(self):
        for name in ("left", "right", "front", "back", "above", "below"):
            object.__setattr__(self, name, _nonnegative(getattr(self, name), name))

    @classmethod
    def symmetric(cls, side: float, *, above: float = 0, below: float = 0):
        return cls(side, side, side, side, above, below)


@dataclass(frozen=True)
class LiftShaft:
    """Axis-aligned shaft described by authoritative inner clear dimensions."""

    center_x: float
    center_y: float
    inner_width: float
    inner_depth: float
    bottom_z: float
    top_z: float
    wall_thickness: float
    material: str = "_emptyname"

    def __post_init__(self):
        object.__setattr__(self, "center_x", _finite(self.center_x, "LIFT_INVALID_SHAFT_WIDTH", "center_x"))
        object.__setattr__(self, "center_y", _finite(self.center_y, "LIFT_INVALID_SHAFT_DEPTH", "center_y"))
        object.__setattr__(self, "inner_width", _positive(self.inner_width, "LIFT_INVALID_SHAFT_WIDTH", "inner_width"))
        object.__setattr__(self, "inner_depth", _positive(self.inner_depth, "LIFT_INVALID_SHAFT_DEPTH", "inner_depth"))
        object.__setattr__(self, "wall_thickness", _positive(self.wall_thickness, "LIFT_INVALID_SHAFT_WIDTH", "wall_thickness"))
        object.__setattr__(self, "bottom_z", _finite(self.bottom_z, "LIFT_STOP_OUTSIDE_SHAFT", "bottom_z"))
        object.__setattr__(self, "top_z", _finite(self.top_z, "LIFT_STOP_OUTSIDE_SHAFT", "top_z"))
        if self.top_z <= self.bottom_z:
            raise LiftError("LIFT_STOP_OUTSIDE_SHAFT", "shaft top_z must be above bottom_z")

    @property
    def outer_width(self): return self.inner_width + 2 * self.wall_thickness
    @property
    def outer_depth(self): return self.inner_depth + 2 * self.wall_thickness

    def generate_brushes(self) -> list[Brush]:
        cx, cy, hw, hd, t = self.center_x, self.center_y, self.inner_width / 2, self.inner_depth / 2, self.wall_thickness
        boxes = (
            (cx-hw-t, cy-hd-t, cx-hw, cy+hd+t),
            (cx+hw, cy-hd-t, cx+hw+t, cy+hd+t),
            (cx-hw, cy-hd-t, cx+hw, cy-hd),
            (cx-hw, cy+hd, cx+hw, cy+hd+t),
        )
        return [create_convex_prism_brush([(x1,y1),(x2,y1),(x2,y2),(x1,y2)], self.bottom_z, self.top_z, self.material)
                for x1, y1, x2, y2 in boxes]


@dataclass(frozen=True)
class LiftPlatform:
    width: float
    depth: float
    thickness: float
    material: str = "_emptyname"

    def __post_init__(self):
        object.__setattr__(self, "width", _positive(self.width, "LIFT_INVALID_PLATFORM_WIDTH", "width"))
        object.__setattr__(self, "depth", _positive(self.depth, "LIFT_INVALID_PLATFORM_DEPTH", "depth"))
        object.__setattr__(self, "thickness", _positive(self.thickness, "LIFT_INVALID_PLATFORM_THICKNESS", "thickness"))

    def brush_at(self, x: float, y: float, top_z: float) -> Brush:
        hw, hd = self.width / 2, self.depth / 2
        return create_convex_prism_brush([(x-hw,y-hd),(x+hw,y-hd),(x+hw,y+hd),(x-hw,y+hd)],
                                         top_z-self.thickness, top_z, self.material)


@dataclass(frozen=True)
class LiftConnector:
    connector: VerticalConnector
    shaft: LiftShaft
    platform: LiftPlatform
    clearance: LiftClearance
    preview_stop_id: str
    travel_resolution: LiftTravelResolution = LiftTravelResolution.EXPLICIT_STOPS

    def __post_init__(self):
        if self.connector.connector_type is not VerticalConnectorType.LIFT:
            raise LiftError("LIFT_INVALID_CONNECTOR_TYPE", "connector type must be LIFT")
        if len(self.connector.stops) < 2:
            raise LiftError("LIFT_TOO_FEW_STOPS", "a Lift requires at least two stops")
        elevations = [stop.anchor.z for stop in self.connector.stops]
        if len(elevations) != len(set(elevations)):
            raise LiftError("LIFT_DUPLICATE_STOP_ELEVATION", "physical stop elevations must be unique")
        x, y = self.connector.stops[0].anchor.x, self.connector.stops[0].anchor.y
        if any(not isclose(s.anchor.x, x, abs_tol=LIFT_TOLERANCE) or not isclose(s.anchor.y, y, abs_tol=LIFT_TOLERANCE)
               for s in self.connector.stops):
            raise LiftError("LIFT_NON_VERTICAL_TRAVEL", "all stop anchors must share X/Y")
        if not isclose(x, self.shaft.center_x, abs_tol=LIFT_TOLERANCE) or not isclose(y, self.shaft.center_y, abs_tol=LIFT_TOLERANCE):
            raise LiftError("LIFT_PLATFORM_EXCEEDS_SHAFT", "stop anchors must be centered in the shaft")
        if self.platform.width + self.clearance.left + self.clearance.right > self.shaft.inner_width + LIFT_TOLERANCE:
            raise LiftError("LIFT_PLATFORM_EXCEEDS_SHAFT", "platform width and clearance exceed inner shaft width")
        if self.platform.depth + self.clearance.front + self.clearance.back > self.shaft.inner_depth + LIFT_TOLERANCE:
            raise LiftError("LIFT_PLATFORM_EXCEEDS_SHAFT", "platform depth and clearance exceed inner shaft depth")
        for stop in self.connector.stops:
            if (stop.anchor.z + self.clearance.above > self.shaft.top_z + LIFT_TOLERANCE or
                    stop.anchor.z - self.platform.thickness - self.clearance.below < self.shaft.bottom_z - LIFT_TOLERANCE):
                raise LiftError("LIFT_STOP_OUTSIDE_SHAFT", f"stop {stop.id} does not fit the shaft span")
        if self.preview_stop_id not in {stop.id for stop in self.connector.stops}:
            raise LiftError("LIFT_INVALID_PREVIEW_STOP", "preview stop must reference this Lift")

    @property
    def id(self): return self.connector.id
    @property
    def stops(self) -> tuple[ConnectorStop, ...]: return self.connector.stops
    @property
    def physical_stops(self): return self.connector.stops_by_z()
    @property
    def lowest_stop_z(self): return self.physical_stops[0].anchor.z
    @property
    def highest_stop_z(self): return self.physical_stops[-1].anchor.z
    @property
    def travel_span(self): return self.highest_stop_z - self.lowest_stop_z
    @property
    def travel_vector(self): return (0.0, 0.0, self.travel_span)
    @property
    def preview_stop(self): return next(s for s in self.stops if s.id == self.preview_stop_id)
    @property
    def platform_top_z(self): return self.preview_stop.anchor.z
    @property
    def platform_bottom_z(self): return self.platform_top_z - self.platform.thickness

    def _grid_compatible(self, grid: float) -> bool:
        values = (self.shaft.center_x, self.shaft.center_y, self.shaft.inner_width, self.shaft.inner_depth,
                  self.shaft.bottom_z, self.shaft.top_z, self.shaft.wall_thickness,
                  self.platform.width, self.platform.depth, self.platform.thickness,
                  self.clearance.left, self.clearance.right, self.clearance.front, self.clearance.back,
                  self.clearance.above, self.clearance.below, *(s.anchor.z for s in self.stops))
        return all(_aligned(v, grid) for v in values)

    @property
    def aligned_to_16(self): return self._grid_compatible(16)
    @property
    def aligned_to_8(self): return self._grid_compatible(8)
    @property
    def warnings(self):
        warnings = []
        if min(self.clearance.left, self.clearance.right, self.clearance.front, self.clearance.back) == 0:
            warnings.append("LIFT_ZERO_CLEARANCE")
        values = (self.shaft.wall_thickness, self.platform.width, self.platform.depth, self.platform.thickness,
                  self.clearance.left, self.clearance.right, self.clearance.front, self.clearance.back)
        if any(0 < value <= 4 for value in values): warnings.append("LIFT_FINE_PRECISION")
        return tuple(warnings)

    def generate_shaft_brushes(self): return self.shaft.generate_brushes()
    def generate_platform_brushes(self):
        stop = self.preview_stop
        return [self.platform.brush_at(stop.anchor.x, stop.anchor.y, stop.anchor.z)]
    def generate_brushes(self): return self.generate_shaft_brushes() + self.generate_platform_brushes()
