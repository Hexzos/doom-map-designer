"""Parametric boundary source geometry and production-footprint evaluation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from dmd.core.footprint import EPSILON, Edge, Footprint2D, Vertex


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


@dataclass(frozen=True)
class LinearSegment(BoundarySegment):
    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        return self.start, self.end


@dataclass(frozen=True)
class ArcSegment(BoundarySegment):
    center: BoundaryPoint | None = None
    radius_x: float | None = None
    radius_y: float | None = None
    start_angle: float | None = None
    sweep_angle: float | None = None
    clockwise: bool = False

    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        raise BoundaryEvaluationError(BoundaryDiagnostic(
            "BOUNDARY_ARC_EVALUATION_DEFERRED",
            "ArcSegment production evaluation is deferred; no linear fallback was used.",
            self.id,
        ))


@dataclass(frozen=True)
class BezierSegment(BoundarySegment):
    control_points: tuple[BoundaryPoint, ...] = ()

    def __post_init__(self) -> None:
        if len(self.control_points) not in (1, 2):
            raise ValueError("BezierSegment requires one quadratic or two cubic control points")

    @property
    def degree(self) -> int:
        return len(self.control_points) + 1

    def evaluate(self) -> tuple[BoundaryPoint, ...]:
        raise BoundaryEvaluationError(BoundaryDiagnostic(
            "BOUNDARY_BEZIER_EVALUATION_DEFERRED",
            "BezierSegment production evaluation is deferred; no linear fallback was used.",
            self.id,
        ))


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

    def evaluated_segments(self) -> list[LinearSegment]:
        if self.bevel_definitions:
            # Imported lazily so the boundary foundation does not depend on a
            # particular parametric editing operation.
            from dmd.core.bevel import evaluate_bevel_segments
            return evaluate_bevel_segments(self)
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

    def evaluate(self) -> Footprint2D:
        segments = self.evaluated_segments()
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
            return Footprint2D(vertices=vertices, edges=edges, closed=self.closed)
        except ValueError as exc:
            raise BoundaryEvaluationError(BoundaryDiagnostic(
                "BOUNDARY_INVALID_PRODUCTION_GEOMETRY", str(exc),
            )) from exc
