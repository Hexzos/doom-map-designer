"""Exact custom-parameter straight staircase brush generation."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite

from dmd.core.geometry import Brush, create_convex_prism_brush
from dmd.core.vertical_connector import VerticalConnector, VerticalConnectorType


STAIR_TOLERANCE = 1e-6


class StaircaseError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _positive(value, code, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
        raise StaircaseError(code, f"{name} must be a positive finite value")
    return float(value)


def _aligned(value: float, grid: float) -> bool:
    return isclose(value / grid, round(value / grid), abs_tol=STAIR_TOLERANCE)


@dataclass(frozen=True)
class StraightStaircase:
    connector: VerticalConnector
    width: float
    rise: float
    run: float
    material: str = "_emptyname"
    tread_thickness: float = 8

    def __post_init__(self):
        if self.connector.connector_type is not VerticalConnectorType.STAIRCASE:
            raise StaircaseError("STAIR_INVALID_CONNECTOR_TYPE", "connector type must be STAIRCASE")
        if len(self.connector.stops) != 2:
            raise StaircaseError("STAIR_REQUIRES_TWO_STOPS", "straight stairs require source and target")
        object.__setattr__(self, "width", _positive(self.width, "STAIR_INVALID_WIDTH", "width"))
        object.__setattr__(self, "rise", _positive(self.rise, "STAIR_INVALID_RISE", "rise"))
        object.__setattr__(self, "run", _positive(self.run, "STAIR_INVALID_RUN", "run"))
        object.__setattr__(self, "tread_thickness", _positive(
            self.tread_thickness, "STAIR_INVALID_TREAD_THICKNESS", "tread_thickness"))
        self._resolved()

    @property
    def id(self) -> str:
        return self.connector.id

    @property
    def name(self) -> str:
        return self.connector.name

    def _resolved(self):
        vertical = self.connector.absolute_vertical_distance
        if vertical <= STAIR_TOLERANCE:
            raise StaircaseError("STAIR_ZERO_VERTICAL_DELTA", "straight stairs require different Z anchors")
        quotient = vertical / self.rise
        count = round(quotient)
        if count < 1 or not isclose(quotient, count, abs_tol=STAIR_TOLERANCE):
            raise StaircaseError("STAIR_RISE_DOES_NOT_DIVIDE_VERTICAL_DISTANCE",
                                 "rise must divide the anchor vertical distance exactly")
        horizontal = self.connector.horizontal_distance
        if horizontal <= STAIR_TOLERANCE:
            raise StaircaseError("STAIR_ZERO_HORIZONTAL_DIRECTION",
                                 "anchor displacement must define an XY heading")
        required = count * self.run
        if not isclose(horizontal, required, abs_tol=STAIR_TOLERANCE):
            raise StaircaseError("STAIR_HORIZONTAL_RUN_MISMATCH",
                                 "anchor XY distance must equal step_count * run")
        return count, required

    @property
    def step_count(self) -> int:
        return self._resolved()[0]

    @property
    def required_horizontal_run(self) -> float:
        return self._resolved()[1]

    @property
    def physical_forward(self) -> tuple[float, float]:
        source, target = self.connector.source_anchor, self.connector.target_anchor
        if source.z > target.z:
            source, target = target, source
        distance = ((target.x-source.x)**2 + (target.y-source.y)**2) ** .5
        return (target.x-source.x) / distance, (target.y-source.y) / distance

    @property
    def aligned_to_16(self) -> bool:
        return self._grid_compatible(16)

    @property
    def aligned_to_8(self) -> bool:
        return self._grid_compatible(8)

    def _grid_compatible(self, grid):
        anchors = (self.connector.source_anchor, self.connector.target_anchor)
        return all(_aligned(value, grid) for value in (
            self.width, self.rise, self.run, self.tread_thickness,
            *(coordinate for anchor in anchors for coordinate in (anchor.x, anchor.y, anchor.z)),
        ))

    @property
    def warnings(self) -> tuple[str, ...]:
        return (("STAIR_FINE_PRECISION",) if min(
            self.width, self.rise, self.run, self.tread_thickness) <= 4 else ())

    def generate_brushes(self) -> list[Brush]:
        count, _ = self._resolved()
        low, high = self.connector.source_anchor, self.connector.target_anchor
        if low.z > high.z:
            low, high = high, low
        fx, fy = self.physical_forward
        rx, ry = -fy, fx
        brushes = []
        for index in range(count):
            start = (low.x + fx * self.run * index, low.y + fy * self.run * index)
            end = (low.x + fx * self.run * (index + 1), low.y + fy * self.run * (index + 1))
            half = self.width / 2
            points = [
                (start[0] - rx * half, start[1] - ry * half),
                (end[0] - rx * half, end[1] - ry * half),
                (end[0] + rx * half, end[1] + ry * half),
                (start[0] + rx * half, start[1] + ry * half),
            ]
            # The top is the walkable surface. FLOATING_TREADS keeps physical
            # thickness independent from rise and leaves the underside open.
            tread_top = low.z + self.rise * (index + 1)
            brushes.append(create_convex_prism_brush(
                points, tread_top - self.tread_thickness, tread_top, self.material,
            ))
        return brushes
