"""M7.1 parametric corner operations evaluated through BoundaryPath."""

from dataclasses import dataclass
from enum import Enum
from math import hypot

from dmd.core.analysis import GeometryComplexityAnalyzer, GeometryLimits
from dmd.core.boundary import (
    BoundaryPath, BoundaryPoint, BoundaryProvenance, LinearSegment,
)
from dmd.core.footprint import EPSILON


class BevelMode(str, Enum):
    CHAMFER = "chamfer"
    POLYGONAL_BEVEL = "polygonal_bevel"


class CornerClassification(str, Enum):
    CONVEX = "convex"
    CONCAVE = "concave"
    DEGENERATE = "degenerate"


@dataclass(frozen=True)
class BevelDiagnostic:
    code: str
    message: str
    corner_id: str | None = None
    requested: float | None = None
    maximum_safe: float | None = None


class BevelOperationError(ValueError):
    def __init__(self, diagnostic: BevelDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


@dataclass(frozen=True)
class BevelDefinition:
    """One logical bevel retained independently of its linear evaluation."""

    id: str
    source_corner_id: str
    mode: BevelMode
    distance: float
    segment_count: int = 1
    source_previous_segment: str | None = None
    source_next_segment: str | None = None
    provenance: BoundaryProvenance | None = None


def _fail(code: str, message: str, corner_id: str | None = None,
          requested: float | None = None, maximum_safe: float | None = None):
    raise BevelOperationError(BevelDiagnostic(
        code, message, corner_id, requested, maximum_safe,
    ))


def _source_points(path: BoundaryPath) -> tuple[BoundaryPoint, ...]:
    if not path.closed:
        _fail("BEVEL_OPEN_PATH_UNSUPPORTED", "M7.1 bevels require a closed BoundaryPath.")
    if not all(isinstance(segment, LinearSegment) for segment in path.segments):
        _fail("BEVEL_NONLINEAR_SOURCE_UNSUPPORTED", "M7.1 requires linear source segments.")
    return tuple(segment.start for segment in path.segments)


def _area(points: tuple[BoundaryPoint, ...]) -> float:
    return sum(a.x * b.y - b.x * a.y for a, b in zip(points, points[1:] + points[:1])) / 2


def _corner_index(path: BoundaryPath, corner_id: str) -> int:
    points = _source_points(path)
    index = next((i for i, point in enumerate(points) if point.id == corner_id), None)
    if index is None:
        _fail("BEVEL_UNKNOWN_CORNER", "Bevel references an unknown source corner.", corner_id)
    return index


def classify_corner(path: BoundaryPath, corner_id: str) -> CornerClassification:
    points = _source_points(path)
    index = _corner_index(path, corner_id)
    previous, corner, following = points[index - 1], points[index], points[(index + 1) % len(points)]
    cross = ((corner.x - previous.x) * (following.y - corner.y)
             - (corner.y - previous.y) * (following.x - corner.x))
    if abs(cross) <= EPSILON:
        return CornerClassification.DEGENERATE
    return CornerClassification.CONVEX if cross * _area(points) > 0 else CornerClassification.CONCAVE


def maximum_safe_bevel_distance(path: BoundaryPath, corner_id: str,
                                 limits: GeometryLimits | None = None) -> float:
    limits = limits or GeometryLimits()
    points = _source_points(path)
    index = _corner_index(path, corner_id)
    previous, corner, following = points[index - 1], points[index], points[(index + 1) % len(points)]
    return max(0.0, min(
        hypot(corner.x - previous.x, corner.y - previous.y),
        hypot(following.x - corner.x, following.y - corner.y),
    ) - limits.min_edge_length)


def _validate(path: BoundaryPath, definitions: tuple[BevelDefinition, ...],
              limits: GeometryLimits) -> None:
    points = _source_points(path)
    if len({item.id for item in definitions}) != len(definitions):
        _fail("BEVEL_DUPLICATE_ID", "BevelDefinition IDs must be unique.")
    if len({item.source_corner_id for item in definitions}) != len(definitions):
        _fail("BEVEL_DUPLICATE_CORNER", "Only one bevel may target a source corner.")
    consumed = {point.id: 0.0 for point in points}
    for item in definitions:
        classification = classify_corner(path, item.source_corner_id)
        if classification is CornerClassification.DEGENERATE:
            _fail("BEVEL_DEGENERATE_CORNER", "Collinear or degenerate corners cannot be beveled.", item.source_corner_id)
        if classification is CornerClassification.CONCAVE:
            _fail("BEVEL_CONCAVE_CORNER_UNSUPPORTED", "Concave corner bevels are deferred.", item.source_corner_id)
        if item.mode not in (BevelMode.CHAMFER, BevelMode.POLYGONAL_BEVEL):
            _fail("BEVEL_INVALID_MODE", "Unsupported bevel mode.", item.source_corner_id)
        if item.distance <= EPSILON:
            _fail("BEVEL_INVALID_DISTANCE", "Distance must be greater than zero.", item.source_corner_id, item.distance)
        if item.mode == BevelMode.CHAMFER and item.segment_count != 1:
            _fail("BEVEL_INVALID_SEGMENT_COUNT", "CHAMFER requires exactly one segment.", item.source_corner_id)
        if item.mode == BevelMode.POLYGONAL_BEVEL and not 1 <= item.segment_count <= 16:
            _fail("BEVEL_INVALID_SEGMENT_COUNT", "POLYGONAL_BEVEL requires 1-16 segments.", item.source_corner_id)
        maximum = maximum_safe_bevel_distance(path, item.source_corner_id, limits)
        if item.distance > maximum + EPSILON:
            _fail("BEVEL_DISTANCE_TOO_LARGE", "Requested distance exceeds the safe maximum.",
                  item.source_corner_id, item.distance, maximum)
        consumed[item.source_corner_id] = item.distance

    for index, start in enumerate(points):
        end = points[(index + 1) % len(points)]
        available = hypot(end.x - start.x, end.y - start.y) - limits.min_edge_length
        requested = consumed[start.id] + consumed[end.id]
        if requested > available + EPSILON:
            _fail("BEVEL_OVERLAP", "Neighbor bevels consume their shared source segment.",
                  end.id, requested, max(0.0, available))


def _toward(start: BoundaryPoint, end: BoundaryPoint, distance: float) -> tuple[float, float]:
    length = hypot(end.x - start.x, end.y - start.y)
    return (start.x + (end.x - start.x) * distance / length,
            start.y + (end.y - start.y) * distance / length)


def evaluate_bevel_segments(path: BoundaryPath,
                            limits: GeometryLimits | None = None) -> list[LinearSegment]:
    """Evaluate all definitions from immutable source segments, never old samples."""
    limits = limits or GeometryLimits()
    definitions = tuple(path.bevel_definitions)
    _validate(path, definitions, limits)
    by_corner = {item.source_corner_id: item for item in definitions}
    source = _source_points(path)
    points: list[BoundaryPoint] = []
    point_provenance: list[BoundaryProvenance | None] = []
    for index, corner in enumerate(source):
        item = by_corner.get(corner.id)
        if item is None:
            points.append(corner)
            point_provenance.append(path.segments[index].provenance)
            continue
        previous, following = source[index - 1], source[(index + 1) % len(source)]
        start = _toward(corner, previous, item.distance)
        end = _toward(corner, following, item.distance)
        count = 1 if item.mode == BevelMode.CHAMFER else item.segment_count
        for sample in range(count + 1):
            t = sample / count
            inverse = 1 - t
            # A bounded polygonal corner approximation. It deliberately does
            # not claim circular-radius or ArcSegment semantics.
            x = inverse * inverse * start[0] + 2 * inverse * t * corner.x + t * t * end[0]
            y = inverse * inverse * start[1] + 2 * inverse * t * corner.y + t * t * end[1]
            points.append(BoundaryPoint(f"{item.id}:p{sample}", x, y))
            point_provenance.append(item.provenance)
    segments = [LinearSegment(
        f"{path.id}:evaluated:{index}", point, points[(index + 1) % len(points)],
        point_provenance[index],
    ) for index, point in enumerate(points)]
    lengths = [hypot(segment.end.x - segment.start.x, segment.end.y - segment.start.y)
               for segment in segments]
    if min(lengths, default=0.0) < limits.min_edge_length - EPSILON:
        _fail("BEVEL_TINY_EDGE", "Evaluated bevel creates an Edge below the configured minimum length.")
    return segments


def _trial(path: BoundaryPath, definitions: tuple[BevelDefinition, ...],
           limits: GeometryLimits) -> None:
    old = path.bevel_definitions
    path.bevel_definitions = list(definitions)
    try:
        footprint = path.evaluate()
        analysis = GeometryComplexityAnalyzer(limits).analyze(footprint, wall_thickness=0)
        if not analysis.solid_supported:
            _fail("BEVEL_COMPLEXITY_LIMIT", "Evaluated geometry exceeds production safety limits.")
        source_winding = 1 if _area(_source_points(path)) > 0 else -1
        evaluated_winding = 1 if footprint.signed_area > 0 else -1
        if source_winding != evaluated_winding:
            _fail("BEVEL_WINDING_CHANGED", "Bevel evaluation changed source winding.")
    finally:
        path.bevel_definitions = old


def apply_bevels(path: BoundaryPath, definitions: list[BevelDefinition],
                  limits: GeometryLimits | None = None) -> BoundaryPath:
    limits = limits or GeometryLimits()
    combined = tuple(path.bevel_definitions) + tuple(definitions)
    _trial(path, combined, limits)
    path.bevel_definitions = list(combined)
    return path


def apply_bevel(path: BoundaryPath, definition: BevelDefinition,
                limits: GeometryLimits | None = None) -> BoundaryPath:
    return apply_bevels(path, [definition], limits)


def apply_to_all_compatible_corners(path: BoundaryPath, mode: BevelMode, distance: float,
                                    segment_count: int = 1, id_prefix: str = "bevel",
                                    limits: GeometryLimits | None = None) -> BoundaryPath:
    definitions = [BevelDefinition(
        f"{id_prefix}:{corner_id}", corner_id, mode, distance, segment_count,
        path.segments[index - 1].id, path.segments[index].id,
    ) for index, corner_id in enumerate(path.source_corner_ids)
       if classify_corner(path, corner_id) is CornerClassification.CONVEX
       and not any(item.source_corner_id == corner_id for item in path.bevel_definitions)]
    return apply_bevels(path, definitions, limits)


def update_bevel(path: BoundaryPath, bevel_id: str, *, distance: float | None = None,
                 segment_count: int | None = None, mode: BevelMode | None = None,
                 limits: GeometryLimits | None = None) -> BoundaryPath:
    if not any(item.id == bevel_id for item in path.bevel_definitions):
        raise ValueError(f"Unknown BevelDefinition ID: {bevel_id}")
    updated = tuple(BevelDefinition(
        item.id, item.source_corner_id, mode or item.mode,
        item.distance if distance is None else distance,
        item.segment_count if segment_count is None else segment_count,
        item.source_previous_segment, item.source_next_segment, item.provenance,
    ) if item.id == bevel_id else item for item in path.bevel_definitions)
    _trial(path, updated, limits or GeometryLimits())
    path.bevel_definitions = list(updated)
    return path


def remove_bevel(path: BoundaryPath, bevel_id: str,
                 limits: GeometryLimits | None = None) -> BoundaryPath:
    remaining = tuple(item for item in path.bevel_definitions if item.id != bevel_id)
    if len(remaining) == len(path.bevel_definitions):
        raise ValueError(f"Unknown BevelDefinition ID: {bevel_id}")
    _trial(path, remaining, limits or GeometryLimits())
    path.bevel_definitions = list(remaining)
    return path
