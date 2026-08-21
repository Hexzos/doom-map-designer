"""M7.1B gap intent analysis and conservative transactional topology repair."""

from dataclasses import dataclass, field, replace
from enum import Enum
from math import atan2, degrees, hypot, isfinite
from typing import Any

from dmd.core.analysis import GeometryComplexityAnalyzer
from dmd.core.boundary import BoundaryPath, BoundaryPoint, BoundarySegment, LinearSegment
from dmd.core.footprint import EPSILON, Footprint2D


class GapIntent(str, Enum):
    LIKELY_ACCIDENTAL = "likely_accidental"
    LIKELY_INTENTIONAL = "likely_intentional"
    AMBIGUOUS = "ambiguous"
    EXPLICIT_OPENING = "explicit_opening"
    UNREPAIRABLE = "unrepairable"


class RepairType(str, Enum):
    EXACT_SNAP = "exact_snap"
    COLLINEAR_GAP = "collinear_gap"
    AXIS_INTERSECTION = "axis_intersection"
    ANGULAR_INTERSECTION = "angular_intersection"


class RepairConfidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class GapSizeBand(str, Enum):
    VERY_SMALL = "very_small"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


@dataclass(frozen=True)
class TopologyToleranceSettings:
    """DMD authoring heuristics; these are not Doom 3 engine limits."""

    geometry_epsilon: float = EPSILON
    join_tolerance: float = 32.0
    repair_tolerance: float = 16.0
    opening_threshold: float = 48.0
    grid_size: float = 16.0
    very_small_ratio: float = 0.01
    small_ratio: float = 0.05
    opening_ratio: float = 0.20

    def __post_init__(self) -> None:
        values = (
            self.geometry_epsilon, self.join_tolerance, self.repair_tolerance,
            self.opening_threshold, self.grid_size,
        )
        if any(not isfinite(value) or value <= 0 for value in values):
            raise ValueError("Topology tolerance values must be finite and positive")
        if self.geometry_epsilon > self.repair_tolerance:
            raise ValueError("geometry_epsilon cannot exceed repair_tolerance")
        if self.repair_tolerance > self.opening_threshold:
            raise ValueError("repair_tolerance cannot exceed opening_threshold")


@dataclass
class TopologyDraft:
    object_id: str
    segments: list[BoundarySegment]
    closed_expected: bool = True
    metadata: dict[str, str] = field(default_factory=dict)
    boundary_path: BoundaryPath | None = None
    source_svg_unchanged: bool = True

    @classmethod
    def from_boundary_path(cls, path: BoundaryPath,
                           metadata: dict[str, str] | None = None) -> "TopologyDraft":
        return cls(path.id, list(path.segments), path.closed, metadata or {}, path)

    @classmethod
    def from_footprint(cls, object_id: str, footprint: Footprint2D,
                       metadata: dict[str, str] | None = None,
                       closed_expected: bool | None = None) -> "TopologyDraft":
        path = BoundaryPath.from_footprint(f"{object_id}:boundary", footprint)
        expected = footprint.closed if closed_expected is None else closed_expected
        return cls(object_id, list(path.segments), expected, metadata or {}, path if expected == path.closed else None)

    @classmethod
    def from_svg_topology(cls, topology: Any, closed_expected: bool = True) -> "TopologyDraft":
        """Adapt M6.2 topology without mutating or coupling to its source SVG."""
        vertex_map = {vertex.id: vertex for vertex in topology.vertices}
        segments = [LinearSegment(
            edge.id,
            BoundaryPoint(edge.start_vertex_id, vertex_map[edge.start_vertex_id].x,
                          vertex_map[edge.start_vertex_id].y),
            BoundaryPoint(edge.end_vertex_id, vertex_map[edge.end_vertex_id].x,
                          vertex_map[edge.end_vertex_id].y),
        ) for edge in topology.edges]
        return cls(topology.topology_id, segments, closed_expected,
                   dict(topology.metadata), source_svg_unchanged=True)


@dataclass(frozen=True)
class GapDiagnostic:
    code: str
    message: str
    gap_id: str


@dataclass(frozen=True)
class RepairProposal:
    repair_type: RepairType
    target_point: BoundaryPoint
    affected_vertices: tuple[str, str]
    affected_edges: tuple[str, str]
    movement_amount: float
    confidence: RepairConfidence
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class OpeningCandidate:
    source_object: str
    gap_id: str
    endpoint_a: BoundaryPoint
    endpoint_b: BoundaryPoint
    gap_width: float
    orientation_degrees: float
    context: dict[str, Any]


@dataclass
class TopologyGap:
    id: str
    object_id: str
    endpoint_a: BoundaryPoint
    endpoint_b: BoundaryPoint
    distance: float
    previous_segment_a: BoundarySegment
    previous_segment_b: BoundarySegment
    average_edge_length: float
    relative_size: float
    size_band: GapSizeBand
    classification: GapIntent | None = None
    confidence: RepairConfidence | None = None
    repair_proposal: RepairProposal | None = None
    diagnostics: list[GapDiagnostic] = field(default_factory=list)
    opening_candidate: OpeningCandidate | None = None
    candidate_count: int = 1


@dataclass(frozen=True)
class TopologyRepairRecord:
    id: str
    object_id: str
    gap_id: str
    repair_type: RepairType
    before: tuple[tuple[float, float], tuple[float, float]]
    after: tuple[float, float]
    confidence: RepairConfidence
    reason: tuple[str, ...]
    validation_result: str
    order: int


@dataclass
class GapAnalysisReport:
    object_id: str
    gaps: list[TopologyGap]
    repair_records: list[TopologyRepairRecord] = field(default_factory=list)
    repaired_footprint: Footprint2D | None = None

    @property
    def extrusion_safe(self) -> bool:
        return self.repaired_footprint is not None and not any(
            gap.classification in {
                GapIntent.AMBIGUOUS, GapIntent.EXPLICIT_OPENING,
                GapIntent.LIKELY_INTENTIONAL, GapIntent.UNREPAIRABLE,
            } for gap in self.gaps
        )


def _distance(first: BoundaryPoint, second: BoundaryPoint) -> float:
    return hypot(second.x - first.x, second.y - first.y)


def _direction(segment: LinearSegment) -> tuple[float, float]:
    length = _distance(segment.start, segment.end)
    return ((segment.end.x - segment.start.x) / length,
            (segment.end.y - segment.start.y) / length)


def _cross(first: tuple[float, float], second: tuple[float, float]) -> float:
    return first[0] * second[1] - first[1] * second[0]


def _dot(first: tuple[float, float], second: tuple[float, float]) -> float:
    return first[0] * second[0] + first[1] * second[1]


class GapDetector:
    def __init__(self, settings: TopologyToleranceSettings | None = None):
        self.settings = settings or TopologyToleranceSettings()

    def detect(self, draft: TopologyDraft) -> list[TopologyGap]:
        if not draft.segments:
            return []
        lengths = [_distance(segment.start, segment.end) for segment in draft.segments]
        average = sum(lengths) / len(lengths)
        pairs = list(zip(draft.segments, draft.segments[1:]))
        if draft.closed_expected:
            pairs.append((draft.segments[-1], draft.segments[0]))
        gaps = []
        for index, (incoming, outgoing) in enumerate(pairs):
            distance = _distance(incoming.end, outgoing.start)
            if distance <= self.settings.geometry_epsilon:
                # Near-coincident but distinct coordinates still need canonicalization.
                if incoming.end.x == outgoing.start.x and incoming.end.y == outgoing.start.y:
                    continue
            gap = TopologyGap(
                f"{draft.object_id}:gap:{index}", draft.object_id,
                incoming.end, outgoing.start, distance, incoming, outgoing,
                average, distance / max(average, self.settings.geometry_epsilon),
                self._size_band(distance, average),
            )
            alternative_starts = {
                segment.start.id for segment in draft.segments
                if segment.id not in {incoming.id, outgoing.id}
                and segment.start.id != outgoing.start.id
                and _distance(incoming.end, segment.start) <= self.settings.join_tolerance
            }
            alternative_ends = {
                segment.end.id for segment in draft.segments
                if segment.id not in {incoming.id, outgoing.id}
                and segment.end.id != incoming.end.id
                and _distance(outgoing.start, segment.end) <= self.settings.join_tolerance
            }
            gap.candidate_count += len(alternative_starts | alternative_ends)
            gap.diagnostics.append(GapDiagnostic("GAP_DETECTED", "Disconnected boundary endpoints detected.", gap.id))
            if not isinstance(incoming, LinearSegment) or not isinstance(outgoing, LinearSegment):
                gap.diagnostics.append(GapDiagnostic(
                    "SVG_CURVE_GAP_DETECTED",
                    "Gap touches parametric curve geometry; tangent repair is deferred.", gap.id,
                ))
            gaps.append(gap)
        return gaps

    def _size_band(self, distance: float, average: float) -> GapSizeBand:
        ratio = distance / max(average, self.settings.geometry_epsilon)
        if distance <= self.settings.geometry_epsilon or ratio <= self.settings.very_small_ratio:
            return GapSizeBand.VERY_SMALL
        if distance <= self.settings.repair_tolerance and ratio <= self.settings.small_ratio:
            return GapSizeBand.SMALL
        if distance >= self.settings.opening_threshold or ratio >= self.settings.opening_ratio:
            return GapSizeBand.LARGE
        return GapSizeBand.MEDIUM


class ContinuityAnalyzer:
    def __init__(self, settings: TopologyToleranceSettings | None = None):
        self.settings = settings or TopologyToleranceSettings()

    def proposal(self, draft: TopologyDraft, gap: TopologyGap) -> RepairProposal | None:
        if not isinstance(gap.previous_segment_a, LinearSegment) or not isinstance(gap.previous_segment_b, LinearSegment):
            return None
        incoming = _direction(gap.previous_segment_a)
        outgoing = _direction(gap.previous_segment_b)
        reasons: list[str] = []
        if gap.distance <= self.settings.geometry_epsilon:
            target = self._canonical(gap.endpoint_a, gap.endpoint_b, draft, reasons)
            return self._proposal(gap, RepairType.EXACT_SNAP, target, RepairConfidence.HIGH, reasons)
        denominator = _cross(incoming, outgoing)
        delta = (gap.endpoint_b.x - gap.endpoint_a.x, gap.endpoint_b.y - gap.endpoint_a.y)
        if abs(denominator) <= self.settings.geometry_epsilon:
            if abs(_cross(delta, incoming)) <= self.settings.geometry_epsilon * max(gap.distance, 1.0):
                target = self._canonical(gap.endpoint_a, gap.endpoint_b, draft, reasons)
                reasons.append("COLLINEAR_CONTINUITY")
                confidence = RepairConfidence.HIGH if gap.distance <= self.settings.repair_tolerance else RepairConfidence.MEDIUM
                return self._proposal(gap, RepairType.COLLINEAR_GAP, target, confidence, reasons)
            return None
        scale = _cross(delta, outgoing) / denominator
        target = BoundaryPoint(
            f"{gap.id}:intersection",
            gap.endpoint_a.x + scale * incoming[0],
            gap.endpoint_a.y + scale * incoming[1],
        )
        movement = max(_distance(gap.endpoint_a, target), _distance(gap.endpoint_b, target))
        axis = self._axis_aligned(incoming) and self._axis_aligned(outgoing)
        reasons.append("ORTHOGONAL_DIRECTIONS" if axis else "ANGULAR_CONTINUITY")
        self._evidence(target, draft, reasons)
        confidence = RepairConfidence.HIGH if movement <= self.settings.repair_tolerance else RepairConfidence.MEDIUM
        return self._proposal(
            gap, RepairType.AXIS_INTERSECTION if axis else RepairType.ANGULAR_INTERSECTION,
            target, confidence, reasons,
        )

    @staticmethod
    def _axis_aligned(direction: tuple[float, float]) -> bool:
        return min(abs(direction[0]), abs(direction[1])) <= 1e-6

    def _canonical(self, first: BoundaryPoint, second: BoundaryPoint,
                   draft: TopologyDraft, reasons: list[str]) -> BoundaryPoint:
        target = BoundaryPoint(f"{draft.object_id}:canonical", (first.x + second.x) / 2, (first.y + second.y) / 2)
        self._evidence(target, draft, reasons)
        return target

    def _evidence(self, target: BoundaryPoint, draft: TopologyDraft, reasons: list[str]) -> None:
        xs = [point.x for segment in draft.segments for point in (segment.start, segment.end)]
        ys = [point.y for segment in draft.segments for point in (segment.start, segment.end)]
        if sum(abs(value - target.x) <= self.settings.join_tolerance for value in xs) >= 2 or \
           sum(abs(value - target.y) <= self.settings.join_tolerance for value in ys) >= 2:
            reasons.append("DOMINANT_COORDINATE")
        angles = [round(degrees(atan2(*reversed(_direction(segment)))) % 180, 3) for segment in draft.segments]
        if any(angles.count(angle) > 1 for angle in angles):
            reasons.append("DOMINANT_ANGLE")
        grid_x = round(target.x / self.settings.grid_size) * self.settings.grid_size
        grid_y = round(target.y / self.settings.grid_size) * self.settings.grid_size
        if hypot(target.x - grid_x, target.y - grid_y) <= self.settings.repair_tolerance:
            reasons.append("GRID_SUPPORT")

    @staticmethod
    def _proposal(gap: TopologyGap, kind: RepairType, target: BoundaryPoint,
                  confidence: RepairConfidence, reasons: list[str]) -> RepairProposal:
        movement = max(_distance(gap.endpoint_a, target), _distance(gap.endpoint_b, target))
        return RepairProposal(kind, target, (gap.endpoint_a.id, gap.endpoint_b.id),
                              (gap.previous_segment_a.id, gap.previous_segment_b.id),
                              movement, confidence, tuple(dict.fromkeys(reasons)))


class GapIntentClassifier:
    OPENING_KEYS = {"opening", "door", "connector"}

    def __init__(self, settings: TopologyToleranceSettings | None = None):
        self.settings = settings or TopologyToleranceSettings()

    def classify(self, draft: TopologyDraft, gap: TopologyGap,
                 proposal: RepairProposal | None) -> None:
        metadata_values = {str(value).strip().lower() for value in draft.metadata.values()}
        if metadata_values & self.OPENING_KEYS or draft.metadata.get("data-dmd-opening", "").lower() in {"1", "true", "yes"}:
            gap.classification, gap.confidence = GapIntent.EXPLICIT_OPENING, RepairConfidence.HIGH
            gap.diagnostics.append(GapDiagnostic("GAP_EXPLICIT_OPENING", "Explicit opening metadata preserves this gap.", gap.id))
            self._opening(draft, gap)
            return
        if gap.candidate_count > 1:
            gap.classification, gap.confidence = GapIntent.AMBIGUOUS, RepairConfidence.LOW
            gap.diagnostics.append(GapDiagnostic("GAP_AMBIGUOUS", "Multiple nearby repair targets require review.", gap.id))
            return
        if draft.boundary_path and draft.boundary_path.bevel_definitions:
            bevel_corners = {item.source_corner_id for item in draft.boundary_path.bevel_definitions}
            if gap.endpoint_a.id in bevel_corners or gap.endpoint_b.id in bevel_corners:
                gap.classification, gap.confidence = GapIntent.AMBIGUOUS, RepairConfidence.LOW
                gap.diagnostics.append(GapDiagnostic("GAP_BEVEL_CONFLICT", "Repair would conflict with active bevel provenance.", gap.id))
                return
        intentional_scale = max(self.settings.opening_threshold,
                                gap.average_edge_length * self.settings.opening_ratio)
        if gap.distance >= intentional_scale:
            gap.classification, gap.confidence = GapIntent.LIKELY_INTENTIONAL, RepairConfidence.MEDIUM
            gap.diagnostics.append(GapDiagnostic("GAP_LIKELY_INTENTIONAL", "Gap scale is consistent with intentional architecture.", gap.id))
            self._opening(draft, gap)
            return
        if proposal and proposal.confidence is RepairConfidence.HIGH and proposal.movement_amount <= self.settings.repair_tolerance:
            gap.classification, gap.confidence = GapIntent.LIKELY_ACCIDENTAL, RepairConfidence.HIGH
            gap.repair_proposal = proposal
            gap.diagnostics.append(GapDiagnostic("GAP_LIKELY_ACCIDENTAL", "Local continuity supports safe repair.", gap.id))
            gap.diagnostics.append(GapDiagnostic({
                RepairType.EXACT_SNAP: "GAP_EXACT_SNAP",
                RepairType.COLLINEAR_GAP: "GAP_COLLINEAR",
                RepairType.AXIS_INTERSECTION: "GAP_AXIS_INTERSECTION",
                RepairType.ANGULAR_INTERSECTION: "GAP_ANGULAR_INTERSECTION",
            }[proposal.repair_type], "Repair proposal created.", gap.id))
            return
        gap.classification, gap.confidence = GapIntent.AMBIGUOUS, RepairConfidence.MEDIUM
        gap.repair_proposal = proposal
        gap.diagnostics.append(GapDiagnostic("GAP_AMBIGUOUS", "Gap requires review; no high-confidence repair exists.", gap.id))

    @staticmethod
    def _opening(draft: TopologyDraft, gap: TopologyGap) -> None:
        gap.opening_candidate = OpeningCandidate(
            draft.object_id, gap.id, gap.endpoint_a, gap.endpoint_b, gap.distance,
            degrees(atan2(gap.endpoint_b.y - gap.endpoint_a.y,
                          gap.endpoint_b.x - gap.endpoint_a.x)),
            {"metadata": dict(draft.metadata), "relative_size": gap.relative_size},
        )


class GapRepairPlanner:
    def __init__(self, settings: TopologyToleranceSettings | None = None):
        self.settings = settings or TopologyToleranceSettings()

    def apply(self, draft: TopologyDraft, report: GapAnalysisReport) -> GapAnalysisReport:
        candidates = [gap for gap in report.gaps if
                      gap.classification is GapIntent.LIKELY_ACCIDENTAL and
                      gap.confidence is RepairConfidence.HIGH and gap.repair_proposal]
        if not candidates:
            return report
        original = list(draft.segments)
        repaired = list(draft.segments)
        try:
            for order, gap in enumerate(candidates, 1):
                proposal = gap.repair_proposal
                incoming_index = next(i for i, item in enumerate(repaired) if item.id == gap.previous_segment_a.id)
                outgoing_index = next(i for i, item in enumerate(repaired) if item.id == gap.previous_segment_b.id)
                incoming, outgoing = repaired[incoming_index], repaired[outgoing_index]
                target = proposal.target_point
                repaired[incoming_index] = replace(incoming, end=target)
                repaired[outgoing_index] = replace(outgoing, start=target)
                report.repair_records.append(TopologyRepairRecord(
                    f"{draft.object_id}:repair:{order}", draft.object_id, gap.id,
                    proposal.repair_type,
                    ((gap.endpoint_a.x, gap.endpoint_a.y), (gap.endpoint_b.x, gap.endpoint_b.y)),
                    (target.x, target.y), proposal.confidence, proposal.reason_codes,
                    "VALIDATED", order,
                ))
            if any(_distance(segment.start, segment.end) <= self.settings.geometry_epsilon
                   for segment in repaired):
                raise ValueError("Repair creates a zero-length segment")
            unresolved = [gap for gap in report.gaps if gap not in candidates]
            footprint = None
            if not unresolved:
                candidate_path = BoundaryPath(
                    draft.boundary_path.id if draft.boundary_path else f"{draft.object_id}:repaired",
                    repaired, draft.closed_expected,
                    draft.boundary_path.provenance if draft.boundary_path else None,
                )
                footprint = candidate_path.evaluate()
                analysis = GeometryComplexityAnalyzer().analyze(footprint, wall_thickness=0)
                if not analysis.solid_supported:
                    raise ValueError("Repaired topology exceeds production geometry limits")
            draft.segments = repaired
            if draft.boundary_path is not None:
                draft.boundary_path.segments = repaired
            report.repaired_footprint = footprint
        except (ValueError, StopIteration) as exc:
            draft.segments = original
            report.repair_records.clear()
            for gap in candidates:
                gap.classification = GapIntent.UNREPAIRABLE
                gap.diagnostics.append(GapDiagnostic(
                    "GAP_UNREPAIRABLE", "Candidate repair could not produce valid topology.", gap.id,
                ))
                gap.diagnostics.append(GapDiagnostic(
                    "GAP_REPAIR_VALIDATION_FAILED", f"Repair rolled back: {exc}", gap.id,
                ))
        return report


class TopologyGapAnalyzer:
    def __init__(self, settings: TopologyToleranceSettings | None = None):
        self.settings = settings or TopologyToleranceSettings()
        self.detector = GapDetector(self.settings)
        self.continuity = ContinuityAnalyzer(self.settings)
        self.classifier = GapIntentClassifier(self.settings)
        self.planner = GapRepairPlanner(self.settings)

    def analyze(self, draft: TopologyDraft, auto_repair: bool = False) -> GapAnalysisReport:
        gaps = self.detector.detect(draft)
        report = GapAnalysisReport(draft.object_id, gaps)
        for gap in gaps:
            proposal = self.continuity.proposal(draft, gap)
            self.classifier.classify(draft, gap, proposal)
        if not gaps and draft.closed_expected:
            try:
                report.repaired_footprint = BoundaryPath(
                    draft.boundary_path.id if draft.boundary_path else f"{draft.object_id}:validated",
                    list(draft.segments), True,
                ).evaluate()
            except ValueError:
                pass
        return self.planner.apply(draft, report) if auto_repair else report


def require_extrusion_safe(report: GapAnalysisReport) -> Footprint2D:
    if not report.extrusion_safe or report.repaired_footprint is None:
        raise ValueError("Unresolved topology gaps block safe Hollow/Solid extrusion")
    return report.repaired_footprint
