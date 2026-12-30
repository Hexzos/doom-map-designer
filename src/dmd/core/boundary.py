"""Parametric boundary source geometry and production-footprint evaluation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from math import atan2, cos, hypot, pi, sin
from typing import Any

from dmd.core.footprint import EPSILON, Edge, Footprint2D, Vertex
from dmd.core.geometry import Bounds2D


@dataclass(frozen=True)
class BoundaryProvenance:
    """Parser-independent origin metadata for parametric geometry."""

    source_type: str | None = None
    source_id: str | None = None
    source_element: str | None = None
    source_command: str | None = None
    source_parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BoundaryPoint:
    id: str
    x: float
    y: float


@dataclass(frozen=True)
class BoundaryDiagnostic:
    code: str
    message: str
    segment_id: str | None = None


class BoundaryEvaluationError(ValueError):
    def __init__(self, diagnostic: BoundaryDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


@dataclass(frozen=True)
class BoundarySegment(ABC):
    id: str
    start: BoundaryPoint
    end: BoundaryPoint
    provenance: BoundaryProvenance | None = None

    @abstractmethod
    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        """Return ordered linear sample points or explicitly reject evaluation."""

    @abstractmethod
    def point_at(self, t: float) -> BoundaryPoint:
        """Evaluate a parametric point without producing production topology."""

    @abstractmethod
    def tangent_at(self, t: float) -> tuple[float, float]:
        """Return a normalized traversal tangent."""

    @property
    @abstractmethod
    def bounds(self) -> Bounds2D:
        """Exact axis-aligned parametric bounds where supported."""

    def approximate_length(self, samples: int = 64) -> float:
        if not 1 <= samples <= 1024:
            raise ValueError("Curve length samples must be in the range 1-1024")
        points = [self.point_at(index / samples) for index in range(samples + 1)]
        return sum(hypot(b.x - a.x, b.y - a.y) for a, b in zip(points, points[1:]))


def _parameter(t: float) -> float:
    if not 0 <= t <= 1:
        raise ValueError("Curve parameter t must be in [0, 1]")
    return t


def _normalized(dx: float, dy: float) -> tuple[float, float]:
    length = hypot(dx, dy)
    if length <= EPSILON:
        raise ValueError("Curve tangent is degenerate")
    return dx / length, dy / length


@dataclass(frozen=True)
class LinearSegment(BoundarySegment):
    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        return self.start, self.end

    def point_at(self, t: float) -> BoundaryPoint:
        t = _parameter(t)
        return BoundaryPoint(f"{self.id}:t", self.start.x + (self.end.x - self.start.x) * t,
                             self.start.y + (self.end.y - self.start.y) * t)

    def tangent_at(self, t: float) -> tuple[float, float]:
        _parameter(t)
        return _normalized(self.end.x - self.start.x, self.end.y - self.start.y)

    @property
    def bounds(self) -> Bounds2D:
        return Bounds2D(min(self.start.x, self.end.x), max(self.start.x, self.end.x),
                        min(self.start.y, self.end.y), max(self.start.y, self.end.y))

    def approximate_length(self, samples: int = 1) -> float:
        return hypot(self.end.x - self.start.x, self.end.y - self.start.y)


@dataclass(frozen=True)
class ArcSegment(BoundarySegment):
    center: BoundaryPoint | None = None
    radius_x: float | None = None
    radius_y: float | None = None
    start_angle: float | None = None
    sweep_angle: float | None = None
    clockwise: bool = False
    x_axis_rotation: float = 0.0
    basis_x: tuple[float, float] | None = None
    basis_y: tuple[float, float] | None = None
    large_arc: bool = False
    sweep_flag: bool = False

    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        raise BoundaryEvaluationError(BoundaryDiagnostic(
            "BOUNDARY_ARC_EVALUATION_DEFERRED",
            "ArcSegment production evaluation is deferred; no linear fallback was used.",
            self.id,
        ))

    def _basis(self) -> tuple[tuple[float, float], tuple[float, float]]:
        if self.basis_x is not None and self.basis_y is not None:
            return self.basis_x, self.basis_y
        if self.radius_x is None or self.radius_y is None:
            raise ValueError("ArcSegment requires radii or transformed ellipse basis vectors")
        angle = self.x_axis_rotation
        return ((self.radius_x * cos(angle), self.radius_x * sin(angle)),
                (-self.radius_y * sin(angle), self.radius_y * cos(angle)))

    def point_at(self, t: float) -> BoundaryPoint:
        t = _parameter(t)
        if self.center is None or self.start_angle is None or self.sweep_angle is None:
            raise ValueError("ArcSegment parametric geometry is incomplete")
        basis_x, basis_y = self._basis()
        angle = self.start_angle + self.sweep_angle * t
        return BoundaryPoint(
            f"{self.id}:t", self.center.x + basis_x[0] * cos(angle) + basis_y[0] * sin(angle),
            self.center.y + basis_x[1] * cos(angle) + basis_y[1] * sin(angle),
        )

    def tangent_at(self, t: float) -> tuple[float, float]:
        t = _parameter(t)
        basis_x, basis_y = self._basis()
        angle = self.start_angle + self.sweep_angle * t
        return _normalized(
            self.sweep_angle * (-basis_x[0] * sin(angle) + basis_y[0] * cos(angle)),
            self.sweep_angle * (-basis_x[1] * sin(angle) + basis_y[1] * cos(angle)),
        )

    def _contains_angle(self, angle: float) -> bool:
        start, sweep = self.start_angle, self.sweep_angle
        if start is None or sweep is None:
            return False
        if sweep >= 0:
            return (angle - start) % (2 * pi) <= sweep + EPSILON
        return (start - angle) % (2 * pi) <= -sweep + EPSILON

    @property
    def bounds(self) -> Bounds2D:
        basis_x, basis_y = self._basis()
        candidates = [self.start_angle, self.start_angle + self.sweep_angle]
        for u, v in ((basis_x[0], basis_y[0]), (basis_x[1], basis_y[1])):
            angle = atan2(v, u)
            candidates.extend((angle, angle + pi))
        points = [self.point_at((angle - self.start_angle) / self.sweep_angle)
                  if 0 <= (angle - self.start_angle) / self.sweep_angle <= 1
                  else BoundaryPoint("candidate", self.center.x + basis_x[0] * cos(angle) + basis_y[0] * sin(angle),
                                     self.center.y + basis_x[1] * cos(angle) + basis_y[1] * sin(angle))
                  for angle in candidates if self._contains_angle(angle)]
        return Bounds2D(min(p.x for p in points), max(p.x for p in points),
                        min(p.y for p in points), max(p.y for p in points))


class BezierKind(str, Enum):
    QUADRATIC = "quadratic"
    CUBIC = "cubic"


@dataclass(frozen=True)
class BezierSegment(BoundarySegment):
    control_points: tuple[BoundaryPoint, ...] = ()

    def __post_init__(self) -> None:
        if len(self.control_points) not in (1, 2):
            raise ValueError("BezierSegment requires one quadratic or two cubic control points")

    @property
    def degree(self) -> int:
        return len(self.control_points) + 1

    @property
    def kind(self) -> BezierKind:
        return BezierKind.QUADRATIC if self.degree == 2 else BezierKind.CUBIC

    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        raise BoundaryEvaluationError(BoundaryDiagnostic(
            "BOUNDARY_BEZIER_EVALUATION_DEFERRED",
            "BezierSegment production evaluation is deferred; no linear fallback was used.",
            self.id,
        ))

    def point_at(self, t: float) -> BoundaryPoint:
        t = _parameter(t)
        u = 1 - t
        if self.kind is BezierKind.QUADRATIC:
            control = self.control_points[0]
            x = u * u * self.start.x + 2 * u * t * control.x + t * t * self.end.x
            y = u * u * self.start.y + 2 * u * t * control.y + t * t * self.end.y
        else:
            first, second = self.control_points
            x = u ** 3 * self.start.x + 3 * u * u * t * first.x + 3 * u * t * t * second.x + t ** 3 * self.end.x
            y = u ** 3 * self.start.y + 3 * u * u * t * first.y + 3 * u * t * t * second.y + t ** 3 * self.end.y
        return BoundaryPoint(f"{self.id}:t", x, y)

    def tangent_at(self, t: float) -> tuple[float, float]:
        t = _parameter(t)
        u = 1 - t
        if self.kind is BezierKind.QUADRATIC:
            control = self.control_points[0]
            dx = 2 * (u * (control.x - self.start.x) + t * (self.end.x - control.x))
            dy = 2 * (u * (control.y - self.start.y) + t * (self.end.y - control.y))
        else:
            first, second = self.control_points
            dx = 3 * (u * u * (first.x - self.start.x) + 2 * u * t * (second.x - first.x) + t * t * (self.end.x - second.x))
            dy = 3 * (u * u * (first.y - self.start.y) + 2 * u * t * (second.y - first.y) + t * t * (self.end.y - second.y))
        return _normalized(dx, dy)

    @staticmethod
    def _roots(values: tuple[float, ...]) -> list[float]:
        if len(values) == 3:
            p0, p1, p2 = values
            denominator = p0 - 2 * p1 + p2
            return [(p0 - p1) / denominator] if abs(denominator) > EPSILON else []
        p0, p1, p2, p3 = values
        a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0
        if abs(a) <= EPSILON:
            return [-c / b] if abs(b) > EPSILON else []
        discriminant = b * b - 4 * a * c
        if discriminant < 0:
            return []
        root = discriminant ** .5
        return [(-b + root) / (2 * a), (-b - root) / (2 * a)]

    @property
    def bounds(self) -> Bounds2D:
        controls = (self.start, *self.control_points, self.end)
        parameters = {0.0, 1.0}
        parameters.update(t for t in self._roots(tuple(point.x for point in controls)) if 0 < t < 1)
        parameters.update(t for t in self._roots(tuple(point.y for point in controls)) if 0 < t < 1)
        points = [self.point_at(t) for t in parameters]
        return Bounds2D(min(p.x for p in points), max(p.x for p in points),
                        min(p.y for p in points), max(p.y for p in points))


def _same_point(first: BoundaryPoint, second: BoundaryPoint) -> bool:
    return abs(first.x - second.x) <= EPSILON and abs(first.y - second.y) <= EPSILON


@dataclass
class BoundaryPath:
    """Ordered parametric source boundary evaluated into production topology."""

    id: str
    segments: list[BoundarySegment]
    closed: bool = True
    provenance: BoundaryProvenance | None = None
    bevel_definitions: list[Any] = field(default_factory=list)
    normalize_winding_on_evaluate: bool = False

    def __post_init__(self) -> None:
        if not self.segments:
            raise ValueError("BoundaryPath requires at least one segment")
        if len({segment.id for segment in self.segments}) != len(self.segments):
            raise ValueError("BoundarySegment IDs must be unique within a BoundaryPath")
        for first, second in zip(self.segments, self.segments[1:]):
            if not _same_point(first.end, second.start):
                raise ValueError("BoundaryPath has disconnected consecutive segments")
        if self.closed and not _same_point(self.segments[-1].end, self.segments[0].start):
            raise ValueError("Closed BoundaryPath endpoints do not meet")

    @classmethod
    def from_footprint(cls, path_id: str, footprint: Footprint2D,
                       provenance: BoundaryProvenance | None = None) -> "BoundaryPath":
        points = {
            vertex.id: BoundaryPoint(vertex.id, vertex.x, vertex.y)
            for vertex in footprint.ordered_vertices
        }
        return cls(path_id, [
            LinearSegment(edge.id, points[edge.start_vertex_id], points[edge.end_vertex_id], provenance)
            for edge in footprint.edges
        ], footprint.closed, provenance)

    @property
    def source_corner_ids(self) -> tuple[str, ...]:
        return tuple(segment.start.id for segment in self.segments)

    def evaluated_segments(self, resolver=None) -> list[LinearSegment]:
        if self.bevel_definitions:
            # Imported lazily so the boundary foundation does not depend on a
            # particular parametric editing operation.
            from dmd.core.bevel import evaluate_bevel_segments
            return evaluate_bevel_segments(self)
        if resolver is not None:
            return resolver.resolve_path(self).segments
        evaluated: list[LinearSegment] = []
        for segment in self.segments:
            segment.evaluate()
            if not isinstance(segment, LinearSegment):
                raise BoundaryEvaluationError(BoundaryDiagnostic(
                    "BOUNDARY_NONLINEAR_EVALUATION_UNSUPPORTED",
                    "Only LinearSegment has production evaluation in M7.0.", segment.id,
                ))
            evaluated.append(segment)
        return evaluated

    def evaluate(self, resolver=None) -> Footprint2D:
        segments = self.evaluated_segments(resolver)
        if not segments:
            raise BoundaryEvaluationError(BoundaryDiagnostic(
                "BOUNDARY_EMPTY_EVALUATION", "BoundaryPath evaluated to no segments.",
            ))
        points: list[BoundaryPoint] = [segments[0].start]
        for segment in segments:
            if not _same_point(points[-1], segment.start):
                raise BoundaryEvaluationError(BoundaryDiagnostic(
                    "BOUNDARY_EVALUATION_DISCONNECTED",
                    "Evaluated linear segments are disconnected.", segment.id,
                ))
            points.append(segment.end)
        if self.closed:
            if not _same_point(points[-1], points[0]):
                raise BoundaryEvaluationError(BoundaryDiagnostic(
                    "BOUNDARY_EVALUATION_OPEN", "Closed BoundaryPath evaluated open.",
                ))
            points.pop()
        vertices = [Vertex(point.id, point.x, point.y) for point in points]
        vertex_map = {vertex.id: vertex for vertex in vertices}
        if len(vertex_map) != len(vertices):
            raise BoundaryEvaluationError(BoundaryDiagnostic(
                "BOUNDARY_DUPLICATE_VERTEX_ID", "Evaluated vertex IDs are not unique.",
            ))
        edges = [Edge(
            segment.id,
            vertices[index].id,
            vertices[(index + 1) % len(vertices)].id,
        ) for index, segment in enumerate(segments)]
        try:
            footprint = Footprint2D(vertices=vertices, edges=edges, closed=self.closed)
            if self.closed and self.normalize_winding_on_evaluate and footprint.signed_area < 0:
                footprint = Footprint2D(vertices=[
                    Vertex(vertex.id, vertex.x, vertex.y)
                    for vertex in reversed(footprint.ordered_vertices)
                ])
            return footprint
        except ValueError as exc:
            raise BoundaryEvaluationError(BoundaryDiagnostic(
                "BOUNDARY_INVALID_PRODUCTION_GEOMETRY", str(exc),
            )) from exc
