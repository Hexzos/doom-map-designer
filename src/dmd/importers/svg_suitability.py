"""Pre-geometry SVG structural suitability diagnostics for M6.1B."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import cos, hypot, pi, sin
from typing import Iterable

from dmd.importers.svg_importer import (
    SVGDocument, SVGElement, SVGGroup, SVGParseResult, SVGPathCommand,
)
from dmd.importers.svg_limits import SVGImportLimits


EPSILON = 1e-8
Point = tuple[float, float]


class ImportStatus(str, Enum):
    READY = "READY"
    READY_WITH_WARNINGS = "READY_WITH_WARNINGS"
    PARTIAL = "PARTIAL"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    REJECTED = "REJECTED"


class ElementStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    SUPPORTED_WITH_WARNING = "SUPPORTED_WITH_WARNING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    UNSUPPORTED = "UNSUPPORTED"
    IGNORED = "IGNORED"


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    REVIEW = "REVIEW"
    ERROR = "ERROR"
    FATAL = "FATAL"


class Complexity(str, Enum):
    SIMPLE = "SIMPLE"
    MODERATE = "MODERATE"
    COMPLEX = "COMPLEX"
    EXCESSIVE = "EXCESSIVE"


class RelationshipType(str, Enum):
    DISJOINT = "DISJOINT"
    TOUCHING = "TOUCHING"
    SHARED_EDGE = "SHARED_EDGE"
    CONTAINED = "CONTAINED"
    PARTIAL_OVERLAP = "PARTIAL_OVERLAP"
    IDENTICAL = "IDENTICAL"


class HollowSuitability(str, Enum):
    CANDIDATE = "HOLLOW_CANDIDATE"
    REVIEW = "HOLLOW_REVIEW"
    UNSUITABLE = "HOLLOW_UNSUITABLE"


class SolidSuitability(str, Enum):
    CANDIDATE = "SOLID_CANDIDATE"
    REVIEW = "SOLID_REVIEW"
    UNSUITABLE = "SOLID_UNSUITABLE"


@dataclass(frozen=True)
class SVGDiagnostic:
    code: str
    severity: Severity
    message: str
    element_id: str | None = None
    suggestion: str | None = None


@dataclass(frozen=True)
class SVGRelationship:
    first_id: str
    second_id: str
    relationship: RelationshipType


@dataclass
class SVGElementSuitability:
    element: SVGElement
    status: ElementStatus
    structural_candidate: bool
    closed: bool
    vertex_count: int
    edge_count: int
    curve_count: int
    complexity: Complexity
    estimated_convex_parts: int
    hollow_suitability: HollowSuitability
    solid_suitability: SolidSuitability
    diagnostics: list[SVGDiagnostic] = field(default_factory=list)
    analysis_points: tuple[Point, ...] = field(default_factory=tuple, repr=False)


@dataclass
class SVGStatistics:
    element_count: int = 0
    structural_candidate_count: int = 0
    closed_path_count: int = 0
    estimated_vertex_count: int = 0
    estimated_edge_count: int = 0
    curve_count: int = 0
    transform_count: int = 0
    max_group_depth: int = 0
    relationship_checks: int = 0
    estimated_decomposition_parts: int = 0


@dataclass
class SVGCompatibilityReport:
    svg_compatibility: str
    structural_suitability: Complexity
    import_status: ImportStatus
    statistics: SVGStatistics
    elements: list[SVGElementSuitability]
    relationships: list[SVGRelationship]
    diagnostics: list[SVGDiagnostic]
    unsupported_features: list[str]
    suggestions: list[str]
    document: SVGDocument | None = field(default=None, repr=False)

    @property
    def can_continue(self) -> bool:
        return self.import_status in {
            ImportStatus.READY, ImportStatus.READY_WITH_WARNINGS, ImportStatus.PARTIAL,
        }

    @property
    def approved_elements(self) -> list[SVGElement]:
        return [item.element for item in self.elements if item.status in {
            ElementStatus.SUPPORTED, ElementStatus.SUPPORTED_WITH_WARNING,
        }]

    @property
    def review_elements(self) -> list[SVGElement]:
        return [item.element for item in self.elements if item.status == ElementStatus.REVIEW_REQUIRED]

    @property
    def rejected_elements(self) -> list[SVGElement]:
        return [item.element for item in self.elements if item.status == ElementStatus.UNSUPPORTED]


def _diagnostic(code: str, severity: Severity, message: str,
                element: SVGElement | None = None, suggestion: str | None = None) -> SVGDiagnostic:
    return SVGDiagnostic(code, severity, message, element.id if element else None, suggestion)


def _walk(document: SVGDocument):
    root_transform_depth = 1 if document.attributes.get("transform") else 0
    for element in document.elements:
        yield element, 0, root_transform_depth + (1 if element.attributes.get("transform") else 0)
    stack = [(group, 1, root_transform_depth + (1 if group.attributes.get("transform") else 0))
             for group in reversed(document.groups)]
    while stack:
        group, depth, transform_depth = stack.pop()
        yield group, depth, transform_depth
        for element in group.elements:
            yield element, depth, transform_depth + (1 if element.attributes.get("transform") else 0)
        for child in reversed(group.groups):
            stack.append((child, depth + 1, transform_depth + (1 if child.attributes.get("transform") else 0)))


def _path_points(commands: list[SVGPathCommand]) -> tuple[list[Point], int]:
    points: list[Point] = []
    current = (0.0, 0.0)
    start = current
    curves = 0
    for command in commands:
        kind = command.command.upper()
        relative = command.relative
        values = command.values
        def point(x, y):
            return (current[0] + x, current[1] + y) if relative else (x, y)
        if kind == "M":
            current = point(values[0], values[1]); start = current; points.append(current)
        elif kind == "L":
            current = point(values[0], values[1]); points.append(current)
        elif kind == "H":
            current = (current[0] + values[0], current[1]) if relative else (values[0], current[1]); points.append(current)
        elif kind == "V":
            current = (current[0], current[1] + values[0]) if relative else (current[0], values[0]); points.append(current)
        elif kind in {"C", "S", "Q", "T", "A"}:
            curves += 1
            current = point(values[-2], values[-1]); points.append(current)
        elif kind == "Z":
            current = start
    return points, curves


def _local_points(element: SVGElement, circle_samples: int) -> tuple[list[Point], int]:
    geometry = element.geometry
    if element.tag == "rect":
        x, y = geometry["x"], geometry["y"]
        w, h = geometry["width"], geometry["height"]
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], 0
    if element.tag in {"polygon", "polyline"}:
        return list(geometry["points"]), 0
    if element.tag == "line":
        return [(geometry["x1"], geometry["y1"]), (geometry["x2"], geometry["y2"])], 0
    if element.tag in {"circle", "ellipse"}:
        cx, cy = geometry["cx"], geometry["cy"]
        rx = geometry["r"] if element.tag == "circle" else geometry["rx"]
        ry = geometry["r"] if element.tag == "circle" else geometry["ry"]
        return [(cx + rx * cos(2 * pi * i / circle_samples),
                 cy + ry * sin(2 * pi * i / circle_samples)) for i in range(circle_samples)], 1
    return _path_points(geometry["commands"])


def _area(points: list[Point] | tuple[Point, ...]) -> float:
    return sum(points[i][0] * points[(i + 1) % len(points)][1] -
               points[(i + 1) % len(points)][0] * points[i][1]
               for i in range(len(points))) / 2 if len(points) >= 3 else 0


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(point: Point, a: Point, b: Point) -> bool:
    return abs(_orientation(a, b, point)) <= EPSILON and (
        min(a[0], b[0]) - EPSILON <= point[0] <= max(a[0], b[0]) + EPSILON and
        min(a[1], b[1]) - EPSILON <= point[1] <= max(a[1], b[1]) + EPSILON)


def _segments(points: tuple[Point, ...]):
    return [(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]


def _proper_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    return _orientation(a, b, c) * _orientation(a, b, d) < -EPSILON and \
        _orientation(c, d, a) * _orientation(c, d, b) < -EPSILON


def _segments_touch(a: Point, b: Point, c: Point, d: Point) -> bool:
    return _proper_cross(a, b, c, d) or any((
        _on_segment(c, a, b), _on_segment(d, a, b),
        _on_segment(a, c, d), _on_segment(b, c, d),
    ))


def _shared_edge(a: Point, b: Point, c: Point, d: Point) -> bool:
    if abs(_orientation(a, b, c)) > EPSILON or abs(_orientation(a, b, d)) > EPSILON:
        return False
    use_x = abs(b[0] - a[0]) >= abs(b[1] - a[1])
    first = sorted((a[0], b[0]) if use_x else (a[1], b[1]))
    second = sorted((c[0], d[0]) if use_x else (c[1], d[1]))
    return min(first[1], second[1]) - max(first[0], second[0]) > EPSILON


def _self_intersects(points: tuple[Point, ...]) -> bool:
    segments = _segments(points)
    for i, (a, b) in enumerate(segments):
        for j in range(i + 1, len(segments)):
            if j in {i, i + 1} or (i == 0 and j == len(segments) - 1):
                continue
            if _segments_touch(a, b, *segments[j]):
                return True
    return False


def _inside(point: Point, polygon: tuple[Point, ...]) -> bool:
    if any(_on_segment(point, a, b) for a, b in _segments(polygon)):
        return True
    inside = False
    x, y = point
    for a, b in _segments(polygon):
        if (a[1] > y) != (b[1] > y):
            crossing_x = (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]
            if x < crossing_x:
                inside = not inside
    return inside


def _bounds(points: tuple[Point, ...]) -> tuple[float, float, float, float]:
    return (min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points))


def _bounds_overlap(a, b) -> bool:
    return not (a[2] < b[0] - EPSILON or b[2] < a[0] - EPSILON or
                a[3] < b[1] - EPSILON or b[3] < a[1] - EPSILON)


def _same_polygon(first: tuple[Point, ...], second: tuple[Point, ...]) -> bool:
    if len(first) != len(second):
        return False
    rounded_first = [(round(x, 7), round(y, 7)) for x, y in first]
    rounded_second = [(round(x, 7), round(y, 7)) for x, y in second]
    for candidate in (rounded_second, list(reversed(rounded_second))):
        for offset in range(len(candidate)):
            if rounded_first == candidate[offset:] + candidate[:offset]:
                return True
    return False


def _relationship(first: tuple[Point, ...], second: tuple[Point, ...]) -> RelationshipType:
    if _same_polygon(first, second):
        return RelationshipType.IDENTICAL
    proper = False
    touching = False
    shared = False
    for a, b in _segments(first):
        for c, d in _segments(second):
            proper |= _proper_cross(a, b, c, d)
            shared |= _shared_edge(a, b, c, d)
            touching |= _segments_touch(a, b, c, d)
    if proper:
        return RelationshipType.PARTIAL_OVERLAP
    first_inside = _inside(first[0], second)
    second_inside = _inside(second[0], first)
    if first_inside or second_inside:
        if shared:
            return RelationshipType.SHARED_EDGE
        if touching:
            return RelationshipType.TOUCHING
        return RelationshipType.CONTAINED
    if shared:
        return RelationshipType.SHARED_EDGE
    if touching:
        return RelationshipType.TOUCHING
    return RelationshipType.DISJOINT


def _complexity(vertices: int, curves: int, concave_parts: int,
                limits: SVGImportLimits) -> Complexity:
    if vertices > limits.max_vertices_per_shape or curves > limits.max_curve_commands or \
            concave_parts > limits.max_estimated_convex_parts:
        return Complexity.EXCESSIVE
    if vertices > limits.max_vertices_per_shape_soft or curves > limits.max_curve_commands_soft or \
            concave_parts > limits.max_estimated_convex_parts_soft:
        return Complexity.COMPLEX
    if vertices > 16 or curves > 4 or concave_parts > 8:
        return Complexity.MODERATE
    return Complexity.SIMPLE


class SVGStructuralSuitabilityAnalyzer:
    def __init__(self, limits: SVGImportLimits | None = None):
        self.limits = limits or SVGImportLimits()

    def analyze(self, source: SVGParseResult | SVGDocument) -> SVGCompatibilityReport:
        parse_result = source if isinstance(source, SVGParseResult) else None
        document = parse_result.document if parse_result else source
        if document is None:
            diagnostics = [_diagnostic("SVG_INVALID_DOCUMENT", Severity.FATAL,
                                       "; ".join(parse_result.errors) or "Invalid SVG document")]
            return SVGCompatibilityReport("INVALID", Complexity.EXCESSIVE, ImportStatus.REJECTED,
                SVGStatistics(), [], [], diagnostics,
                list(parse_result.unsupported_features), [], None)

        limits = self.limits
        diagnostics: list[SVGDiagnostic] = []
        element_results: list[SVGElementSuitability] = []
        relationships: list[SVGRelationship] = []
        stats = SVGStatistics()
        nodes = list(_walk(document))
        elements = [(node, depth, transform_depth) for node, depth, transform_depth in nodes
                    if isinstance(node, SVGElement)]
        stats.element_count = len(elements) + (len(parse_result.unsupported_features) if parse_result else 0)
        stats.max_group_depth = max((depth for _, depth, _ in nodes), default=0)
        stats.transform_count = bool(document.attributes.get("transform")) + sum(
            bool(node.attributes.get("transform")) for node, _, _ in nodes)
        max_transform_depth = max((transform_depth for _, _, transform_depth in nodes), default=0)

        if stats.element_count > limits.max_document_elements:
            diagnostics.append(_diagnostic("SVG_TOO_MANY_ELEMENTS", Severity.FATAL,
                "Document element count exceeds the configured hard safety limit.", suggestion="Export only architectural vectors."))
        elif stats.element_count > limits.max_document_elements_soft:
            diagnostics.append(_diagnostic("SVG_TOO_MANY_ELEMENTS", Severity.REVIEW,
                "Document element count exceeds the configured soft limit."))
        if stats.max_group_depth > limits.max_group_depth:
            diagnostics.append(_diagnostic("SVG_NESTING_DEPTH_EXCEEDED", Severity.FATAL,
                "Group nesting exceeds the configured hard safety limit."))
        elif stats.max_group_depth > limits.max_group_depth_soft:
            diagnostics.append(_diagnostic("SVG_NESTING_DEPTH_EXCEEDED", Severity.REVIEW,
                "Group nesting exceeds the configured soft limit."))
        if max_transform_depth > limits.max_transform_depth:
            diagnostics.append(_diagnostic("SVG_TRANSFORM_COMPLEXITY", Severity.FATAL,
                "Transform nesting exceeds the configured hard safety limit."))
        elif max_transform_depth > limits.max_transform_depth_soft:
            diagnostics.append(_diagnostic("SVG_TRANSFORM_COMPLEXITY", Severity.REVIEW,
                "Transform nesting exceeds the configured soft limit."))

        artboard_attrs = []
        for node, _, _ in nodes:
            artboard_attrs.extend(name for name in node.attributes if "artboard" in name.lower() or "page" in name.lower())
        artboard_attrs.extend(name for name in document.attributes if "artboard" in name.lower() or "page" in name.lower())
        if artboard_attrs:
            diagnostics.append(_diagnostic("SVG_MULTIPAGE_METADATA", Severity.REVIEW,
                "Page or artboard metadata has no universal SVG structural meaning.",
                suggestion="Export each intended artboard separately or use explicit DMD Deck metadata."))

        hard_document_failure = any(item.severity == Severity.FATAL for item in diagnostics)
        if not hard_document_failure:
            for element, _, _ in elements:
                element_results.append(self._analyze_element(element, document, diagnostics))

        stats.structural_candidate_count = sum(item.structural_candidate for item in element_results)
        stats.closed_path_count = sum(item.element.tag == "path" and item.closed for item in element_results)
        stats.estimated_vertex_count = sum(item.vertex_count for item in element_results)
        stats.estimated_edge_count = sum(item.edge_count for item in element_results)
        stats.curve_count = sum(item.curve_count for item in element_results)
        stats.estimated_decomposition_parts = sum(item.estimated_convex_parts for item in element_results)

        self._total_limits(stats, diagnostics)
        if not any(item.severity == Severity.FATAL for item in diagnostics):
            self._relationships(element_results, relationships, diagnostics, stats)
        self._propagate_relationship_status(element_results, relationships, diagnostics)

        complexity = self._document_complexity(stats, diagnostics)
        if complexity == Complexity.EXCESSIVE and not any(d.code == "SVG_ILLUSTRATION_LIKE_COMPLEXITY" for d in diagnostics):
            diagnostics.append(_diagnostic("SVG_ILLUSTRATION_LIKE_COMPLEXITY", Severity.FATAL,
                "Measured vector complexity resembles illustration-oriented geometry.",
                suggestion="Isolate and export only architectural vectors."))

        unsupported = list(parse_result.unsupported_features) if parse_result else []
        suggestions = list(dict.fromkeys(d.suggestion for d in diagnostics if d.suggestion))
        status = self._status(element_results, diagnostics, unsupported)
        return SVGCompatibilityReport(
            "VALID", complexity, status, stats, element_results, relationships,
            diagnostics, unsupported, suggestions, document,
        )

    def _analyze_element(self, element: SVGElement, document: SVGDocument,
                         document_diagnostics: list[SVGDiagnostic]) -> SVGElementSuitability:
        limits = self.limits
        local, curves = _local_points(element, limits.circle_analysis_samples)
        points = tuple(element.world_transform.apply(*point) for point in local)
        closed = element.tag in {"rect", "polygon", "circle", "ellipse"} or bool(element.geometry.get("closed"))
        compound_path = element.tag == "path" and sum(
            command.command.upper() == "M" for command in element.geometry["commands"]
        ) > 1
        candidate = closed and not compound_path and curves == 0
        edges = len(points) if closed else max(0, len(points) - 1)
        diagnostics: list[SVGDiagnostic] = []
        duplicate = any(hypot(points[(i + 1) % len(points)][0] - points[i][0],
                              points[(i + 1) % len(points)][1] - points[i][1]) <= EPSILON
                        for i in range(edges)) if edges else False
        degenerate = closed and not compound_path and curves == 0 and (
            len(points) < 3 or abs(_area(points)) <= EPSILON or duplicate)
        self_intersection = closed and not compound_path and curves == 0 and \
            len(points) >= 4 and _self_intersects(points)
        viewport_scale = self._viewport_scale(document, points)
        tiny = any(hypot(b[0] - a[0], b[1] - a[1]) < viewport_scale * limits.tiny_edge_ratio
                   for a, b in (_segments(points) if closed else zip(points, points[1:]))) if len(points) > 1 else False
        reflex = self._reflex_count(points) if closed and not degenerate else 0
        estimated_parts = max(1, reflex + 1) if closed else 0
        complexity = _complexity(len(points), curves, estimated_parts, limits)
        status = ElementStatus.SUPPORTED if closed else ElementStatus.SUPPORTED_WITH_WARNING
        if compound_path:
            diagnostics.append(_diagnostic("SVG_COMPOUND_PATH", Severity.WARNING,
                "Independent path subpaths require separate production topology objects.", element))
            status = ElementStatus.SUPPORTED_WITH_WARNING
        if not closed:
            diagnostics.append(_diagnostic("SVG_OPEN_GEOMETRY", Severity.WARNING,
                "Open geometry is not a closed structural candidate.", element))
        if degenerate:
            diagnostics.append(_diagnostic("SVG_DEGENERATE_SHAPE", Severity.ERROR,
                "Shape has zero area, collapsed edges, or duplicate consecutive points.", element,
                "Correct the source vector before import.")); status = ElementStatus.UNSUPPORTED
        if self_intersection:
            diagnostics.append(_diagnostic("SVG_SELF_INTERSECTION", Severity.ERROR,
                "Closed candidate crosses itself.", element,
                "Resolve the self-intersection in the source SVG.")); status = ElementStatus.UNSUPPORTED
        if tiny:
            diagnostics.append(_diagnostic("SVG_TINY_EDGE", Severity.REVIEW,
                "Shape contains an edge that is tiny relative to the document scale.", element,
                "Review or simplify the source vector."))
            if status != ElementStatus.UNSUPPORTED:
                status = ElementStatus.REVIEW_REQUIRED
        path_commands = len(element.geometry.get("commands", []))
        if path_commands > limits.max_path_commands or complexity == Complexity.EXCESSIVE:
            diagnostics.append(_diagnostic("SVG_PATH_COMPLEXITY_EXCEEDED", Severity.ERROR,
                "Element exceeds a configured hard structural complexity limit.", element,
                "Simplify the source vector or isolate architectural geometry.")); status = ElementStatus.UNSUPPORTED
        elif path_commands > limits.max_path_commands_soft or complexity == Complexity.COMPLEX:
            diagnostics.append(_diagnostic("SVG_PATH_COMPLEXITY_EXCEEDED", Severity.REVIEW,
                "Element exceeds a configured soft structural complexity limit.", element)); status = ElementStatus.REVIEW_REQUIRED
        if curves > limits.max_curve_commands:
            diagnostics.append(_diagnostic("SVG_CURVE_COMPLEXITY_EXCEEDED", Severity.ERROR,
                "Curve count exceeds the configured hard limit.", element)); status = ElementStatus.UNSUPPORTED
        elif curves:
            diagnostics.append(_diagnostic("SVG_CURVE_GEOMETRY_REVIEW", Severity.WARNING,
                "Curves are estimated only; production flattening is not performed.", element))
            if curves > limits.max_curve_commands_soft and status != ElementStatus.UNSUPPORTED:
                status = ElementStatus.REVIEW_REQUIRED
            elif status == ElementStatus.SUPPORTED:
                status = ElementStatus.SUPPORTED_WITH_WARNING
        if closed and document.view_box and points:
            bounds = _bounds(points)
            view = document.view_box
            viewport = (view.min_x, view.min_y, view.min_x + view.width, view.min_y + view.height)
            if not _bounds_overlap(bounds, viewport):
                diagnostics.append(_diagnostic("SVG_OUTSIDE_VIEWPORT", Severity.WARNING,
                    "Element lies completely outside the primary viewBox.", element,
                    "Check for forgotten artwork or alternate artboard content."))
                if status == ElementStatus.SUPPORTED:
                    status = ElementStatus.SUPPORTED_WITH_WARNING
        document_diagnostics.extend(diagnostics)
        unsuitable = status == ElementStatus.UNSUPPORTED
        review = status == ElementStatus.REVIEW_REQUIRED or tiny or curves > 0 or complexity in {Complexity.COMPLEX, Complexity.EXCESSIVE}
        return SVGElementSuitability(
            element, status, candidate, closed, len(points), edges, curves, complexity,
            estimated_parts,
            HollowSuitability.UNSUITABLE if unsuitable else HollowSuitability.REVIEW if review else HollowSuitability.CANDIDATE,
            SolidSuitability.UNSUITABLE if unsuitable else SolidSuitability.REVIEW if complexity in {Complexity.COMPLEX, Complexity.EXCESSIVE} else SolidSuitability.CANDIDATE,
            diagnostics, points,
        )

    @staticmethod
    def _viewport_scale(document: SVGDocument, points: tuple[Point, ...]) -> float:
        if document.view_box:
            return hypot(document.view_box.width, document.view_box.height)
        if points:
            bounds = _bounds(points)
            return max(hypot(bounds[2] - bounds[0], bounds[3] - bounds[1]), 1.0)
        return 1.0

    @staticmethod
    def _reflex_count(points: tuple[Point, ...]) -> int:
        if len(points) < 4:
            return 0
        sign = 1 if _area(points) > 0 else -1
        return sum(sign * _orientation(points[i - 1], points[i], points[(i + 1) % len(points)]) < -EPSILON
                   for i in range(len(points)))

    def _total_limits(self, stats: SVGStatistics, diagnostics: list[SVGDiagnostic]):
        limits = self.limits
        checks = [
            (stats.structural_candidate_count, limits.max_structural_elements_soft, limits.max_structural_elements, "SVG_TOO_MANY_STRUCTURAL_ELEMENTS"),
            (stats.estimated_vertex_count, limits.max_total_vertices_soft, limits.max_total_vertices, "SVG_VERTEX_BUDGET_EXCEEDED"),
            (stats.estimated_edge_count, limits.max_total_edges_soft, limits.max_total_edges, "SVG_EDGE_BUDGET_EXCEEDED"),
            (stats.closed_path_count, limits.max_closed_paths_soft, limits.max_closed_paths, "SVG_CLOSED_PATH_BUDGET_EXCEEDED"),
            (stats.estimated_decomposition_parts, limits.max_estimated_convex_parts_soft,
             limits.max_estimated_convex_parts, "SVG_DECOMPOSITION_ESTIMATE_EXCEEDED"),
        ]
        for value, soft, hard, code in checks:
            if value > hard:
                diagnostics.append(_diagnostic(code, Severity.FATAL, "Configured hard document safety limit exceeded."))
            elif value > soft:
                diagnostics.append(_diagnostic(code, Severity.REVIEW, "Configured soft document safety limit exceeded."))

    def _relationships(self, elements: list[SVGElementSuitability], relationships: list[SVGRelationship],
                       diagnostics: list[SVGDiagnostic], stats: SVGStatistics):
        candidates = [item for item in elements if item.structural_candidate and item.closed
                      and item.status != ElementStatus.UNSUPPORTED and len(item.analysis_points) >= 3]
        bounds = [_bounds(item.analysis_points) for item in candidates]
        for first_index, first in enumerate(candidates):
            for second_index in range(first_index + 1, len(candidates)):
                second = candidates[second_index]
                if not _bounds_overlap(bounds[first_index], bounds[second_index]):
                    continue
                if stats.relationship_checks >= self.limits.max_overlap_checks:
                    diagnostics.append(_diagnostic("SVG_ANALYSIS_BUDGET_EXCEEDED", Severity.FATAL,
                        "Relationship analysis stopped at its configured check budget."))
                    return
                stats.relationship_checks += 1
                kind = _relationship(first.analysis_points, second.analysis_points)
                if kind != RelationshipType.DISJOINT:
                    relationships.append(SVGRelationship(
                        first.element.id or f"{first.element.tag}@{first_index}",
                        second.element.id or f"{second.element.tag}@{second_index}", kind))

    @staticmethod
    def _propagate_relationship_status(elements, relationships, diagnostics):
        by_id = {item.element.id: item for item in elements if item.element.id}
        codes = {
            RelationshipType.PARTIAL_OVERLAP: "SVG_PARTIAL_OVERLAP",
            RelationshipType.CONTAINED: "SVG_CONTAINMENT_AMBIGUITY",
            RelationshipType.IDENTICAL: "SVG_IDENTICAL_OVERLAP",
            RelationshipType.SHARED_EDGE: "SVG_SHARED_EDGE",
        }
        for relationship in relationships:
            code = codes.get(relationship.relationship)
            if not code:
                continue
            review = relationship.relationship in {
                RelationshipType.PARTIAL_OVERLAP, RelationshipType.CONTAINED, RelationshipType.IDENTICAL,
            }
            diagnostic = _diagnostic(code, Severity.REVIEW if review else Severity.INFO,
                f"{relationship.first_id} and {relationship.second_id}: {relationship.relationship.value}.",
                suggestion="Separate or annotate ambiguous structural candidates." if review else None)
            diagnostics.append(diagnostic)
            if review:
                for identifier in (relationship.first_id, relationship.second_id):
                    item = by_id.get(identifier)
                    if item and item.status != ElementStatus.UNSUPPORTED:
                        item.status = ElementStatus.REVIEW_REQUIRED
                        item.diagnostics.append(diagnostic)

    def _document_complexity(self, stats, diagnostics) -> Complexity:
        if any(d.severity == Severity.FATAL for d in diagnostics):
            return Complexity.EXCESSIVE
        if any(d.code in {"SVG_PATH_COMPLEXITY_EXCEEDED", "SVG_CURVE_COMPLEXITY_EXCEEDED"}
               and d.severity == Severity.ERROR for d in diagnostics):
            return Complexity.EXCESSIVE
        if any(d.code in {"SVG_VERTEX_BUDGET_EXCEEDED", "SVG_EDGE_BUDGET_EXCEEDED",
                          "SVG_TOO_MANY_ELEMENTS", "SVG_TOO_MANY_STRUCTURAL_ELEMENTS"}
               and d.severity == Severity.REVIEW for d in diagnostics):
            return Complexity.COMPLEX
        if stats.estimated_vertex_count > 128 or stats.curve_count > 12 or stats.element_count > 64:
            return Complexity.MODERATE
        return Complexity.SIMPLE

    @staticmethod
    def _status(elements, diagnostics, unsupported) -> ImportStatus:
        if any(d.severity == Severity.FATAL for d in diagnostics):
            return ImportStatus.REJECTED
        if any(item.status == ElementStatus.REVIEW_REQUIRED for item in elements) or \
                any(d.severity == Severity.REVIEW for d in diagnostics):
            return ImportStatus.REVIEW_REQUIRED
        rejected = any(item.status == ElementStatus.UNSUPPORTED for item in elements)
        approved = any(item.status in {ElementStatus.SUPPORTED, ElementStatus.SUPPORTED_WITH_WARNING} for item in elements)
        if rejected and approved:
            return ImportStatus.PARTIAL
        if rejected and not approved:
            return ImportStatus.REJECTED
        if any(d.severity == Severity.WARNING for d in diagnostics) or unsupported:
            return ImportStatus.READY_WITH_WARNINGS
        return ImportStatus.READY
