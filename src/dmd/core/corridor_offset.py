"""Production offset construction for constant-width parametric Corridors."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import hypot, isfinite

from dmd.core.boundary import ArcSegment, BoundaryPath, LinearSegment
from dmd.core.config import DEFAULT_CORRIDOR_MITER_LIMIT, MIN_CORRIDOR_WIDTH
from dmd.core.curve_resolution import AdaptiveCurveResolver, CurvePathResolution, CurveResolutionPolicy
from dmd.core.footprint import EPSILON, Footprint2D, Point2D


Point = tuple[float, float]


class CorridorJoinMode(str, Enum):
    MITER = "MITER"
    BEVEL = "BEVEL"


class CorridorCapMode(str, Enum):
    BUTT = "BUTT"
    SQUARE = "SQUARE"


class CorridorBoundarySide(str, Enum):
    LEFT = "LEFT"
    RIGHT = "RIGHT"
    START_CAP = "START_CAP"
    END_CAP = "END_CAP"


@dataclass(frozen=True)
class CorridorOffsetDiagnostic:
    code: str
    message: str


class CorridorOffsetError(ValueError):
    def __init__(self, diagnostic: CorridorOffsetDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


@dataclass(frozen=True)
class CorridorEdgeProvenance:
    side: CorridorBoundarySide
    source_centerline_path: str
    source_segment_id: str | None
    source_t0: float | None = None
    source_t1: float | None = None


@dataclass
class CorridorOffsetResult:
    source_centerline: BoundaryPath
    centerline_evaluation: CurvePathResolution
    footprint: Footprint2D
    edge_provenance: list[CorridorEdgeProvenance]
    diagnostics: list[CorridorOffsetDiagnostic] = field(default_factory=list)


def _unit(a: Point, b: Point) -> Point:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    if length <= EPSILON:
        raise CorridorOffsetError(CorridorOffsetDiagnostic(
            "CORRIDOR_CENTERLINE_DEGENERATE", "Centerline contains a zero-length evaluated segment."))
    return dx / length, dy / length


def _normal(direction: Point, side: float) -> Point:
    return -direction[1] * side, direction[0] * side


def _offset(point: Point, normal: Point, distance: float) -> Point:
    return point[0] + normal[0] * distance, point[1] + normal[1] * distance


def _line_intersection(point_a: Point, direction_a: Point,
                       point_b: Point, direction_b: Point) -> Point | None:
    denominator = direction_a[0] * direction_b[1] - direction_a[1] * direction_b[0]
    if abs(denominator) <= EPSILON:
        return None
    dx, dy = point_b[0] - point_a[0], point_b[1] - point_a[1]
    amount = (dx * direction_b[1] - dy * direction_b[0]) / denominator
    return point_a[0] + direction_a[0] * amount, point_a[1] + direction_a[1] * amount


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _proper_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    return _orientation(a, b, c) * _orientation(a, b, d) < -EPSILON and \
        _orientation(c, d, a) * _orientation(c, d, b) < -EPSILON


def _self_intersects(points: list[Point], closed: bool = False) -> bool:
    edges = list(zip(points, points[1:]))
    if closed:
        edges.append((points[-1], points[0]))
    for i, first in enumerate(edges):
        for j, second in enumerate(edges[i + 1:], i + 1):
            if j == i + 1 or (closed and i == 0 and j == len(edges) - 1):
                continue
            if _proper_cross(*first, *second):
                return True
    return False


def _source(segment: LinearSegment) -> tuple[str | None, float | None, float | None]:
    provenance = segment.provenance
    parameters = provenance.source_parameters if provenance else {}
    return (parameters.get("source_path_segment", provenance.source_id if provenance else segment.id),
            parameters.get("source_t0"), parameters.get("source_t1"))


class CorridorOffsetResolver:
    def __init__(self, policy: CurveResolutionPolicy | None = None,
                 miter_limit: float = DEFAULT_CORRIDOR_MITER_LIMIT,
                 minimum_width: float = MIN_CORRIDOR_WIDTH):
        if not isfinite(miter_limit) or miter_limit < 1:
            raise ValueError("miter_limit must be finite and at least 1")
        self.policy = policy or CurveResolutionPolicy()
        self.miter_limit = miter_limit
        self.minimum_width = minimum_width

    def resolve(self, centerline: BoundaryPath, width: float,
                join_mode: CorridorJoinMode = CorridorJoinMode.MITER,
                cap_mode: CorridorCapMode = CorridorCapMode.BUTT) -> CorridorOffsetResult:
        if centerline.closed:
            raise CorridorOffsetError(CorridorOffsetDiagnostic(
                "CORRIDOR_CLOSED_CENTERLINE_DEFERRED", "Closed loop Corridor offsets are deferred in M7.5."))
        if not isfinite(width) or width < self.minimum_width:
            raise CorridorOffsetError(CorridorOffsetDiagnostic(
                "CORRIDOR_WIDTH_INVALID", f"Corridor width must be finite and at least {self.minimum_width}."))
        half = width / 2
        for segment in centerline.segments:
            if isinstance(segment, ArcSegment):
                radii = [value for value in (segment.radius_x, segment.radius_y) if value is not None]
                if radii and min(radii) <= half + self.policy.min_segment_length:
                    raise CorridorOffsetError(CorridorOffsetDiagnostic(
                        "CORRIDOR_RADIUS_TOO_SMALL_FOR_WIDTH",
                        "Arc inner radius collapses at the requested Corridor width."))
        evaluation = AdaptiveCurveResolver(self.policy).resolve_path(centerline)
        segments = evaluation.segments
        points: list[Point] = [(segments[0].start.x, segments[0].start.y)]
        points.extend((segment.end.x, segment.end.y) for segment in segments)
        if _self_intersects(points):
            raise CorridorOffsetError(CorridorOffsetDiagnostic(
                "CORRIDOR_CENTERLINE_SELF_INTERSECTION", "Self-intersecting centerlines are unsupported."))
        directions = [_unit(a, b) for a, b in zip(points, points[1:])]
        diagnostics: list[CorridorOffsetDiagnostic] = []
        left = self._side(points, directions, half, 1, join_mode, diagnostics)
        right = self._side(points, directions, half, -1, join_mode, diagnostics)
        if cap_mode is CorridorCapMode.SQUARE:
            start_shift = (-directions[0][0] * half, -directions[0][1] * half)
            end_shift = (directions[-1][0] * half, directions[-1][1] * half)
            left[0] = (left[0][0] + start_shift[0], left[0][1] + start_shift[1])
            right[0] = (right[0][0] + start_shift[0], right[0][1] + start_shift[1])
            left[-1] = (left[-1][0] + end_shift[0], left[-1][1] + end_shift[1])
            right[-1] = (right[-1][0] + end_shift[0], right[-1][1] + end_shift[1])
        polygon = [*left, *reversed(right)]
        if _self_intersects(left) or _self_intersects(right) or _self_intersects(polygon, True):
            raise CorridorOffsetError(CorridorOffsetDiagnostic(
                "CORRIDOR_OFFSET_SELF_INTERSECTION", "Offset boundaries intersect or collapse."))
        try:
            footprint = Footprint2D(points=[Point2D(*point) for point in polygon])
        except ValueError as exc:
            raise CorridorOffsetError(CorridorOffsetDiagnostic(
                "CORRIDOR_OFFSET_SELF_INTERSECTION", str(exc))) from exc
        edge_sources: list[CorridorEdgeProvenance] = []
        left_count = len(left) - 1
        right_count = len(right) - 1
        for index in range(left_count):
            source = _source(segments[min(index, len(segments) - 1)])
            edge_sources.append(CorridorEdgeProvenance(CorridorBoundarySide.LEFT, centerline.id, *source))
        edge_sources.append(CorridorEdgeProvenance(CorridorBoundarySide.END_CAP, centerline.id, None))
        for index in range(right_count - 1, -1, -1):
            source = _source(segments[min(index, len(segments) - 1)])
            edge_sources.append(CorridorEdgeProvenance(CorridorBoundarySide.RIGHT, centerline.id, *source))
        edge_sources.append(CorridorEdgeProvenance(CorridorBoundarySide.START_CAP, centerline.id, None))
        # Bevel joins add extra boundary edges; retain side/path identity even
        # when no single source interval owns the joining cut.
        while len(edge_sources) < len(footprint.edges):
            edge_sources.insert(max(0, len(edge_sources) - 1), CorridorEdgeProvenance(
                CorridorBoundarySide.LEFT, centerline.id, None))
        return CorridorOffsetResult(centerline, evaluation, footprint,
                                    edge_sources[:len(footprint.edges)], diagnostics)

    def _side(self, points: list[Point], directions: list[Point], distance: float,
              side: float, join_mode: CorridorJoinMode,
              diagnostics: list[CorridorOffsetDiagnostic]) -> list[Point]:
        output = [_offset(points[0], _normal(directions[0], side), distance)]
        for index in range(1, len(points) - 1):
            previous, following = directions[index - 1], directions[index]
            previous_point = _offset(points[index], _normal(previous, side), distance)
            following_point = _offset(points[index], _normal(following, side), distance)
            intersection = _line_intersection(previous_point, previous, following_point, following)
            ratio = hypot(intersection[0] - points[index][0], intersection[1] - points[index][1]) / distance if intersection else 1
            turn = previous[0] * following[1] - previous[1] * following[0]
            outer_corner = turn * side < 0
            use_miter = intersection is not None and (
                not outer_corner or (join_mode is CorridorJoinMode.MITER and ratio <= self.miter_limit))
            if use_miter:
                output.append(intersection)
            else:
                if outer_corner and join_mode is CorridorJoinMode.MITER and ratio > self.miter_limit:
                    diagnostics.append(CorridorOffsetDiagnostic(
                        "CORRIDOR_MITER_LIMIT_EXCEEDED", "Miter exceeded the configured limit; BEVEL fallback used."))
                if hypot(previous_point[0] - following_point[0], previous_point[1] - following_point[1]) <= EPSILON:
                    output.append(previous_point)
                else:
                    output.extend((previous_point, following_point))
        output.append(_offset(points[-1], _normal(directions[-1], side), distance))
        return output
