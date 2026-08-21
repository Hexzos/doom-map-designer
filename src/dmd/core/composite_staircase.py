"""Two-flight L/U stair composition over the validated straight generator."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isclose, isfinite

from dmd.core.geometry import Brush, create_convex_prism_brush
from dmd.core.straight_staircase import (
    STAIR_TOLERANCE, StaircaseError, StraightStaircase, _aligned, _positive,
)
from dmd.core.vertical_connector import (
    ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType,
)


class CompositeStairShape(str, Enum):
    L_SHAPED = "L_SHAPED"
    U_SHAPED = "U_SHAPED"


class StairTurn(str, Enum):
    LEFT = "LEFT"
    RIGHT = "RIGHT"


@dataclass(frozen=True)
class StairFlight:
    staircase: StraightStaircase

    @property
    def start_anchor(self): return self.staircase.connector.source_anchor
    @property
    def end_anchor(self): return self.staircase.connector.target_anchor
    @property
    def step_count(self): return self.staircase.step_count
    @property
    def direction(self): return self.staircase.physical_forward
    def generate_brushes(self): return self.staircase.generate_brushes()


@dataclass(frozen=True)
class StairLanding:
    center_start: tuple[float, float]
    center_end: tuple[float, float]
    right: tuple[float, float]
    width: float
    bottom_z: float
    elevation: float
    material: str = "_emptyname"
    thickness: float = 8

    def generate_brushes(self) -> list[Brush]:
        half = self.width / 2
        rx, ry = self.right
        a, b = self.center_start, self.center_end
        points = [(a[0]-rx*half, a[1]-ry*half), (b[0]-rx*half, b[1]-ry*half),
                  (b[0]+rx*half, b[1]+ry*half), (a[0]+rx*half, a[1]+ry*half)]
        return [create_convex_prism_brush(
            points, self.elevation - self.thickness, self.elevation, self.material)]


@dataclass(frozen=True)
class CompositeStaircase:
    connector: VerticalConnector
    shape: CompositeStairShape
    width: float
    rise: float
    run: float
    landing_depth: float
    initial_heading: tuple[float, float]
    turn: StairTurn = StairTurn.LEFT
    first_flight_steps: int | None = None
    flight_gap: float = 0
    material: str = "_emptyname"
    tread_thickness: float = 8

    def __post_init__(self):
        if self.connector.connector_type is not VerticalConnectorType.STAIRCASE:
            raise StaircaseError("STAIR_INVALID_CONNECTOR_TYPE", "connector type must be STAIRCASE")
        if not isinstance(self.shape, CompositeStairShape):
            raise StaircaseError("STAIR_INVALID_SHAPE", "unsupported composite stair shape")
        if not isinstance(self.turn, StairTurn):
            raise StaircaseError("STAIR_INVALID_TURN", "turn must be LEFT or RIGHT")
        object.__setattr__(self, "width", _positive(self.width, "STAIR_INVALID_WIDTH", "width"))
        object.__setattr__(self, "rise", _positive(self.rise, "STAIR_INVALID_RISE", "rise"))
        object.__setattr__(self, "run", _positive(self.run, "STAIR_INVALID_RUN", "run"))
        object.__setattr__(self, "landing_depth", _positive(
            self.landing_depth, "STAIR_INVALID_LANDING_DEPTH", "landing_depth"))
        object.__setattr__(self, "tread_thickness", _positive(
            self.tread_thickness, "STAIR_INVALID_TREAD_THICKNESS", "tread_thickness"))
        if (isinstance(self.flight_gap, bool) or not isinstance(self.flight_gap, (int, float))
                or not isfinite(self.flight_gap) or self.flight_gap < 0):
            raise StaircaseError("STAIR_INVALID_FLIGHT_GAP", "flight_gap must be finite and non-negative")
        hx, hy = self.initial_heading
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v)
                   for v in (hx, hy)) or hypot(hx, hy) <= STAIR_TOLERANCE:
            raise StaircaseError("STAIR_INVALID_INITIAL_HEADING", "heading must be finite and non-zero")
        length = hypot(hx, hy)
        object.__setattr__(self, "initial_heading", (hx/length, hy/length))
        self._resolve()

    @property
    def id(self): return self.connector.id

    def _resolve(self):
        low, high = self.connector.source_anchor, self.connector.target_anchor
        if low.z > high.z: low, high = high, low
        vertical = high.z - low.z
        if vertical <= STAIR_TOLERANCE:
            raise StaircaseError("STAIR_ZERO_VERTICAL_DELTA", "composite stairs require different Z anchors")
        quotient, total = vertical / self.rise, round(vertical / self.rise)
        if total < 2 or not isclose(quotient, total, abs_tol=STAIR_TOLERANCE):
            raise StaircaseError("STAIR_RISE_DOES_NOT_DIVIDE_VERTICAL_DISTANCE",
                                 "rise must divide vertical distance into at least two steps")
        first = total // 2 if self.first_flight_steps is None else self.first_flight_steps
        if isinstance(first, bool) or not isinstance(first, int) or first <= 0 or first >= total:
            raise StaircaseError("STAIR_INVALID_FLIGHT_SPLIT", "both flights require at least one step")
        second = total - first
        fx, fy = self.initial_heading
        rx, ry = -fy, fx
        side = -1 if self.turn is StairTurn.LEFT else 1
        f2 = (side*rx, side*ry) if self.shape is CompositeStairShape.L_SHAPED else (-fx, -fy)
        p0 = (low.x, low.y)
        p1 = (p0[0]+fx*first*self.run, p0[1]+fy*first*self.run)
        if self.shape is CompositeStairShape.L_SHAPED:
            p2 = (p1[0]+f2[0]*self.landing_depth, p1[1]+f2[1]*self.landing_depth)
            landing_right = (-f2[1], f2[0]); landing_width = self.width
        else:
            lateral = side * (self.width + self.flight_gap)
            p2 = (p1[0]+rx*lateral, p1[1]+ry*lateral)
            landing_right = (-side*ry, side*rx)
            landing_width = self.landing_depth
        resolved = (p2[0]+f2[0]*second*self.run, p2[1]+f2[1]*second*self.run)
        if not (isclose(resolved[0], high.x, abs_tol=STAIR_TOLERANCE)
                and isclose(resolved[1], high.y, abs_tol=STAIR_TOLERANCE)):
            raise StaircaseError("STAIR_COMPOSITE_ENDPOINT_MISMATCH",
                                 "composite path does not resolve to target anchor")
        landing_z = low.z + first*self.rise
        def anchor(point, z, deck): return ConnectorAnchor(point[0], point[1], z, deck)
        def flight(identifier, start, end):
            connector = VerticalConnector(f"{self.id}:{identifier}", identifier,
                VerticalConnectorType.STAIRCASE, (ConnectorStop("source", start), ConnectorStop("target", end)))
            return StairFlight(StraightStaircase(
                connector, self.width, self.rise, self.run, self.material, self.tread_thickness))
        flights = (
            flight("flight_1", anchor(p0, low.z, low.deck_id), anchor(p1, landing_z, low.deck_id)),
            flight("flight_2", anchor(p2, landing_z, high.deck_id), anchor(resolved, high.z, high.deck_id)),
        )
        landing_end = p2 if self.shape is CompositeStairShape.L_SHAPED else (
            p2[0]+rx*side*self.width/2, p2[1]+ry*side*self.width/2)
        landing_start = p1 if self.shape is CompositeStairShape.L_SHAPED else (
            p1[0]-rx*side*self.width/2, p1[1]-ry*side*self.width/2)
        landing = StairLanding(landing_start, landing_end, landing_right, landing_width,
                               low.z, landing_z, self.material, self.tread_thickness)
        return low, high, total, first, second, flights, landing, resolved

    @property
    def total_step_count(self): return self._resolve()[2]
    @property
    def flight_step_counts(self): return self._resolve()[3:5]
    @property
    def flights(self): return self._resolve()[5]
    @property
    def landing(self): return self._resolve()[6]
    @property
    def resolved_endpoint(self): return self._resolve()[7]
    @property
    def landing_elevation(self): return self.landing.elevation

    @property
    def aligned_to_16(self): return self._grid(16)
    @property
    def aligned_to_8(self): return self._grid(8)
    def _grid(self, grid):
        return all(_aligned(v, grid) for v in (
            self.width, self.rise, self.run, self.landing_depth, self.flight_gap,
            self.tread_thickness,
            *(c for a in (self.connector.source_anchor, self.connector.target_anchor)
              for c in (a.x, a.y, a.z))))
    @property
    def warnings(self):
        return (("STAIR_FINE_PRECISION",) if min(
            self.width, self.rise, self.run, self.landing_depth,
            self.tread_thickness) <= 4 else ())

    def generate_brushes(self) -> list[Brush]:
        return [*self.flights[0].generate_brushes(), *self.landing.generate_brushes(),
                *self.flights[1].generate_brushes()]
