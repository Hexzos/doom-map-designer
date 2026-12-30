"""Deterministic adaptive linearization of parametric boundary curves."""

from dataclasses import dataclass, field
from enum import Enum
from math import hypot

from dmd.core.boundary import (
    ArcSegment, BezierSegment, BoundaryPath, BoundaryPoint,
    BoundaryProvenance, BoundarySegment, LinearSegment,
)
from dmd.core.footprint import EPSILON


class CurveQuality(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CUSTOM = "custom"


class ComplexityAction(str, Enum):
    REDUCE_RESOLUTION = "reduce_resolution"
    REVIEW = "review"
    REJECT = "reject"


@dataclass(frozen=True)
class CurveResolutionPolicy:
    quality: CurveQuality = CurveQuality.MEDIUM
    max_chord_error: float | None = None
    min_segment_length: float = 8.0
    max_segments_per_curve: int = 64
    max_segments_per_path: int = 128
    max_subdivision_depth: int = 12
    complexity_action: ComplexityAction = ComplexityAction.REDUCE_RESOLUTION

    def __post_init__(self) -> None:
        error = self.effective_chord_error
        if error <= 0 or self.min_segment_length <= 0:
            raise ValueError("Curve error and minimum segment length must be positive")
        if not 1 <= self.max_segments_per_curve <= self.max_segments_per_path:
            raise ValueError("Curve segment limits are inconsistent")
        if not 1 <= self.max_subdivision_depth <= 24:
            raise ValueError("max_subdivision_depth must be in the range 1-24")
        if self.quality is CurveQuality.CUSTOM and self.max_chord_error is None:
            raise ValueError("CUSTOM quality requires max_chord_error")

    @property
    def effective_chord_error(self) -> float:
        if self.max_chord_error is not None:
            return self.max_chord_error
        return {
            CurveQuality.LOW: 16.0,
            CurveQuality.MEDIUM: 4.0,
            CurveQuality.HIGH: 2.0,
            CurveQuality.CUSTOM: 4.0,
        }[self.quality]

    @property
    def minimum_arc_segments_per_quarter(self) -> int:
        return {
            CurveQuality.LOW: 2,
            CurveQuality.MEDIUM: 3,
            CurveQuality.HIGH: 4,
            CurveQuality.CUSTOM: 1,
        }[self.quality]


@dataclass(frozen=True)
class CurveResolutionDiagnostic:
    code: str
    message: str
    source_segment_id: str
    requested_error: float | None = None
    actual_error: float | None = None


class CurveResolutionError(ValueError):
    def __init__(self, diagnostic: CurveResolutionDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


@dataclass
class EvaluatedCurveGroup:
    source_segment: BoundarySegment
    segments: list[LinearSegment]
    diagnostics: list[CurveResolutionDiagnostic] = field(default_factory=list)


@dataclass
class CurvePathResolution:
    source_path: BoundaryPath
    segments: list[LinearSegment]
    curve_groups: list[EvaluatedCurveGroup]
    diagnostics: list[CurveResolutionDiagnostic]


def _distance_to_chord(point: BoundaryPoint, start: BoundaryPoint,
                       end: BoundaryPoint) -> float:
    dx, dy = end.x - start.x, end.y - start.y
    length = hypot(dx, dy)
    if length <= EPSILON:
        return hypot(point.x - start.x, point.y - start.y)
    return abs(dy * point.x - dx * point.y + end.x * start.y - end.y * start.x) / length


class AdaptiveCurveResolver:
    def __init__(self, policy: CurveResolutionPolicy | None = None):
        self.policy = policy or CurveResolutionPolicy()

    def resolve_segment(self, segment: BoundarySegment,
                        source_path_id: str | None = None) -> EvaluatedCurveGroup:
        if isinstance(segment, LinearSegment):
            return EvaluatedCurveGroup(segment, [segment])
        if not isinstance(segment, (ArcSegment, BezierSegment)):
            raise CurveResolutionError(CurveResolutionDiagnostic(
                "CURVE_EVALUATION_INVALID", "Unsupported parametric segment type.", segment.id,
            ))
        intervals: list[tuple[float, float, float]] = []
        diagnostics: list[CurveResolutionDiagnostic] = []
        self._subdivide(segment, 0.0, 1.0, 0, intervals, diagnostics)
        intervals.sort(key=lambda item: item[0])
        intervals = self._enforce_arc_minimum(segment, intervals)
        if len(intervals) > self.policy.max_segments_per_curve:
            diagnostic = CurveResolutionDiagnostic(
                "CURVE_SEGMENT_LIMIT_EXCEEDED",
                "Requested chord error exceeds the configured per-curve segment ceiling.",
                segment.id, self.policy.effective_chord_error,
            )
            diagnostics.append(diagnostic)
            if self.policy.complexity_action is ComplexityAction.REJECT:
                raise CurveResolutionError(CurveResolutionDiagnostic(
                    "CURVE_TOO_COMPLEX", "Curve cannot be resolved within safety limits.", segment.id,
                ))
            intervals = self._reduce_intervals(intervals, self.policy.max_segments_per_curve)
            diagnostics.append(CurveResolutionDiagnostic(
                "CURVE_RESOLUTION_REDUCED",
                "Resolution was reduced to preserve editability and segment limits.",
                segment.id, self.policy.effective_chord_error,
            ))
        output = []
        for index, (t0, t1, error) in enumerate(intervals):
            start, end = segment.point_at(t0), segment.point_at(t1)
            length = hypot(end.x - start.x, end.y - start.y)
            if length <= EPSILON:
                continue
            if length < self.policy.min_segment_length - EPSILON:
                raise CurveResolutionError(CurveResolutionDiagnostic(
                    "CURVE_MIN_EDGE_LIMIT",
                    "Curve resolution would create an Edge below the configured minimum length.",
                    segment.id, self.policy.effective_chord_error, error,
                ))
            provenance = BoundaryProvenance(
                "evaluated_curve", segment.id,
                segment.provenance.source_element if segment.provenance else None,
                segment.provenance.source_command if segment.provenance else None,
                {**(segment.provenance.source_parameters if segment.provenance else {}),
                 "source_path_segment": segment.id, "source_t0": t0, "source_t1": t1},
            )
            if source_path_id is not None:
                provenance.source_parameters["source_boundary_path"] = source_path_id
            start = BoundaryPoint(f"{segment.id}:sample:{index}", start.x, start.y)
            end = BoundaryPoint(f"{segment.id}:sample:{index + 1}", end.x, end.y)
            output.append(LinearSegment(
                f"{segment.id}:linear:{index}", start, end, provenance,
            ))
        if not output:
            raise CurveResolutionError(CurveResolutionDiagnostic(
                "CURVE_TOO_COMPLEX", "Curve produced no safe editable linear segments.", segment.id,
            ))
        diagnostics.append(CurveResolutionDiagnostic(
            "CURVE_RESOLVED", f"Curve resolved into {len(output)} linear segments.",
            segment.id, self.policy.effective_chord_error,
            max((item[2] for item in intervals), default=0.0),
        ))
        return EvaluatedCurveGroup(segment, output, diagnostics)

    def _subdivide(self, segment: BoundarySegment, t0: float, t1: float, depth: int,
                   output: list[tuple[float, float, float]],
                   diagnostics: list[CurveResolutionDiagnostic]) -> None:
        start, end = segment.point_at(t0), segment.point_at(t1)
        quarter = t0 + (t1 - t0) * .25
        middle = (t0 + t1) / 2
        three_quarter = t0 + (t1 - t0) * .75
        error = max(_distance_to_chord(segment.point_at(t), start, end)
                    for t in (quarter, middle, three_quarter))
        chord = hypot(end.x - start.x, end.y - start.y)
        should_split = error > self.policy.effective_chord_error
        if should_split and chord / 2 < self.policy.min_segment_length:
            diagnostics.append(CurveResolutionDiagnostic(
                "CURVE_MIN_EDGE_LIMIT",
                "Chord error cannot be improved without producing impractically short Edges.",
                segment.id, self.policy.effective_chord_error, error,
            ))
            output.append((t0, t1, error))
            return
        if should_split and depth >= self.policy.max_subdivision_depth:
            diagnostics.append(CurveResolutionDiagnostic(
                "CURVE_MAX_DEPTH_REACHED", "Adaptive subdivision reached its configured depth.",
                segment.id, self.policy.effective_chord_error, error,
            ))
            output.append((t0, t1, error))
            return
        if should_split:
            self._subdivide(segment, t0, middle, depth + 1, output, diagnostics)
            self._subdivide(segment, middle, t1, depth + 1, output, diagnostics)
        else:
            output.append((t0, t1, error))

    def _enforce_arc_minimum(self, segment: BoundarySegment,
                             intervals: list[tuple[float, float, float]]):
        if not isinstance(segment, ArcSegment):
            return intervals
        quarters = max(1.0, abs(segment.sweep_angle or 0.0) / (3.141592653589793 / 2))
        minimum = max(1, round(quarters * self.policy.minimum_arc_segments_per_quarter))
        if len(intervals) >= minimum:
            return intervals
        return [(index / minimum, (index + 1) / minimum, 0.0) for index in range(minimum)]

    @staticmethod
    def _reduce_intervals(intervals: list[tuple[float, float, float]], maximum: int):
        return [(index / maximum, (index + 1) / maximum, float("nan"))
                for index in range(maximum)]

    def resolve_path(self, path: BoundaryPath) -> CurvePathResolution:
        segments: list[LinearSegment] = []
        groups: list[EvaluatedCurveGroup] = []
        diagnostics: list[CurveResolutionDiagnostic] = []
        for source in path.segments:
            group = self.resolve_segment(source, path.id)
            segments.extend(group.segments)
            diagnostics.extend(group.diagnostics)
            if not isinstance(source, LinearSegment):
                groups.append(group)
        if len(segments) > self.policy.max_segments_per_path:
            raise CurveResolutionError(CurveResolutionDiagnostic(
                "CURVE_TOO_COMPLEX", "Evaluated path exceeds the configured segment limit.", path.id,
            ))
        return CurvePathResolution(path, segments, groups, diagnostics)
