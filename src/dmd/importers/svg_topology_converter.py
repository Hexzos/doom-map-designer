"""M6.2 conversion from approved SVG elements to production Vertex/Edge."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import hypot, isfinite
import re

from dmd.core.footprint import Edge, Vertex, circle_approximation_points, snap_value
from dmd.importers.svg_importer import SVGElement, SVGPathCommand
from dmd.importers.svg_coordinates import SVGToDMDCoordinateTransform
from dmd.importers.svg_limits import SVGImportLimits
from dmd.importers.svg_suitability import (
    ElementStatus, SVGCompatibilityReport, SVGElementSuitability,
)


EPSILON = 1e-8
Point = tuple[float, float]


@dataclass(frozen=True)
class SVGTopologyConversionOptions:
    # Neutral numeric scale; this does not assert physical SVG/Doom equivalence.
    units_per_svg_unit: float = 1.0
    snap_to_grid: bool = False
    grid_size: float = 16.0
    simplify_collinear: bool = True
    allow_review_elements: bool = False
    circle_segments: int = 16
    max_circle_segments: int = 64
    coordinate_tolerance: float = EPSILON

    def __post_init__(self):
        if not isfinite(self.units_per_svg_unit) or self.units_per_svg_unit <= 0:
            raise ValueError("units_per_svg_unit must be finite and positive")
        if not isfinite(self.grid_size) or self.grid_size <= 0:
            raise ValueError("grid_size must be finite and positive")
        if self.circle_segments < 3 or self.circle_segments > self.max_circle_segments:
            raise ValueError("circle_segments is outside the configured bounds")
        if self.coordinate_tolerance <= 0:
            raise ValueError("coordinate_tolerance must be positive")


@dataclass(frozen=True)
class SVGConversionDiagnostic:
    code: str
    message: str
    source_element_id: str | None = None
    topology_id: str | None = None


@dataclass
class SVGTopologyObject:
    source_element_id: str | None
    source_element_type: str
    source_group_path: tuple[str, ...]
    topology_id: str
    closed: bool
    vertices: list[Vertex]
    edges: list[Edge]
    metadata: dict[str, str]
    diagnostics: list[SVGConversionDiagnostic] = field(default_factory=list)
    group_metadata: tuple[dict[str, str], ...] = ()


@dataclass
class SVGGeometryConversionStatistics:
    source_elements_processed: int = 0
    topology_objects_created: int = 0
    vertices_created: int = 0
    edges_created: int = 0
    closed_topologies: int = 0
    open_topologies: int = 0
    elements_deferred: int = 0
    elements_rejected: int = 0


@dataclass
class SVGGeometryConversionResult:
    converted_objects: list[SVGTopologyObject] = field(default_factory=list)
    warnings: list[SVGConversionDiagnostic] = field(default_factory=list)
    errors: list[SVGConversionDiagnostic] = field(default_factory=list)
    source_element_map: dict[str, list[SVGTopologyObject]] = field(default_factory=dict)
    statistics: SVGGeometryConversionStatistics = field(default_factory=SVGGeometryConversionStatistics)


def _safe_identifier(raw: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
    return normalized or "element"


def _signed_area(points: list[Point]) -> float:
    return sum(
        points[index][0] * points[(index + 1) % len(points)][1]
        - points[(index + 1) % len(points)][0] * points[index][1]
        for index in range(len(points))
    ) / 2 if len(points) >= 3 else 0.0


def _near(first: Point, second: Point, tolerance: float) -> bool:
    return hypot(first[0] - second[0], first[1] - second[1]) <= tolerance


def _cleanup_duplicates(points: list[Point], closed: bool, tolerance: float) -> tuple[list[Point], int]:
    clean: list[Point] = []
    removed = 0
    for point in points:
        if clean and _near(clean[-1], point, tolerance):
            removed += 1
        else:
            clean.append(point)
    if closed and len(clean) > 1 and _near(clean[0], clean[-1], tolerance):
        clean.pop()
        removed += 1
    return clean, removed


def _collinear(first: Point, middle: Point, last: Point, tolerance: float) -> bool:
    cross = ((middle[0] - first[0]) * (last[1] - middle[1])
             - (middle[1] - first[1]) * (last[0] - middle[0]))
    scale = max(hypot(middle[0] - first[0], middle[1] - first[1]),
                hypot(last[0] - middle[0], last[1] - middle[1]), 1.0)
    if abs(cross) > tolerance * scale:
        return False
    return ((middle[0] - first[0]) * (last[0] - middle[0])
            + (middle[1] - first[1]) * (last[1] - middle[1])) >= -tolerance


def _simplify(points: list[Point], closed: bool, tolerance: float) -> tuple[list[Point], int]:
    if len(points) < (3 if closed else 3):
        return points, 0
    result = list(points)
    removed = 0
    changed = True
    while changed and len(result) >= (4 if closed else 3):
        changed = False
        indices = range(len(result)) if closed else range(1, len(result) - 1)
        for index in indices:
            if _collinear(result[index - 1], result[index], result[(index + 1) % len(result)], tolerance):
                del result[index]
                removed += 1
                changed = True
                break
    return result, removed


def _path_subpaths(commands: list[SVGPathCommand]) -> list[tuple[list[Point], bool, bool]]:
    subpaths: list[tuple[list[Point], bool, bool]] = []
    points: list[Point] = []
    current = (0.0, 0.0)
    start = current
    has_curve = False

    def finish(closed: bool = False):
        nonlocal points, has_curve
        if points:
            subpaths.append((points, closed, has_curve))
        points = []
        has_curve = False

    for command in commands:
        kind = command.command.upper()
        values = command.values
        relative = command.relative

        def endpoint(x: float, y: float) -> Point:
            return (current[0] + x, current[1] + y) if relative else (x, y)

        if kind == "M":
            finish()
            current = endpoint(values[0], values[1])
            start = current
            points = [current]
        elif kind == "L":
            current = endpoint(values[0], values[1]); points.append(current)
        elif kind == "H":
            current = ((current[0] + values[0], current[1]) if relative
                       else (values[0], current[1])); points.append(current)
        elif kind == "V":
            current = ((current[0], current[1] + values[0]) if relative
                       else (current[0], values[0])); points.append(current)
        elif kind in {"C", "S", "Q", "T", "A"}:
            has_curve = True
            current = endpoint(values[-2], values[-1])
            points.append(current)
        elif kind == "Z":
            current = start
            finish(True)
    finish()
    return subpaths


def _raw_topologies(element: SVGElement, options: SVGTopologyConversionOptions):
    geometry = element.geometry
    if element.tag == "rect":
        if geometry["rx"] or geometry["ry"]:
            return [], "SVG_ROUNDED_RECT_DEFERRED"
        x, y, width, height = (geometry[name] for name in ("x", "y", "width", "height"))
        return [([(x, y), (x + width, y), (x + width, y + height), (x, y + height)], True, False)], None
    if element.tag in {"polygon", "polyline"}:
        return [(list(geometry["points"]), element.tag == "polygon", False)], None
    if element.tag == "line":
        return [([(geometry["x1"], geometry["y1"]), (geometry["x2"], geometry["y2"])], False, False)], None
    if element.tag in {"circle", "ellipse"}:
        radius_x = geometry["r"] if element.tag == "circle" else geometry["rx"]
        radius_y = geometry["r"] if element.tag == "circle" else geometry["ry"]
        points = circle_approximation_points(
            geometry["cx"], geometry["cy"], radius_x, radius_y,
            options.circle_segments, options.max_circle_segments,
        )
        return [([(point.x, point.y) for point in points], True, False)], None
    return _path_subpaths(geometry["commands"]), None


class SVGTopologyConverter:
    """Convert only M6.1B-approved elements into production Vertex/Edge sets."""

    def __init__(self, options: SVGTopologyConversionOptions | None = None,
                 limits: SVGImportLimits | None = None):
        self.options = options or SVGTopologyConversionOptions()
        self.limits = limits or SVGImportLimits()
        if self.options.circle_segments > self.limits.max_vertices_per_shape:
            raise ValueError("circle_segments exceeds the DMD per-shape safety limit")

    def convert(self, report: SVGCompatibilityReport) -> SVGGeometryConversionResult:
        result = SVGGeometryConversionResult()
        coordinate_transform = (SVGToDMDCoordinateTransform.from_document(report.document)
                                if report.document else SVGToDMDCoordinateTransform())
        if coordinate_transform.diagnostic:
            result.warnings.append(SVGConversionDiagnostic(
                coordinate_transform.diagnostic.code,
                coordinate_transform.diagnostic.message,
            ))
        for source_index, suitability in enumerate(report.elements):
            result.statistics.source_elements_processed += 1
            if suitability.status == ElementStatus.UNSUPPORTED:
                result.statistics.elements_rejected += 1
                continue
            if suitability.status == ElementStatus.REVIEW_REQUIRED and not self.options.allow_review_elements:
                result.statistics.elements_deferred += 1
                result.warnings.append(SVGConversionDiagnostic(
                    "SVG_REVIEW_ELEMENT_DEFERRED", "Review-required element was not converted by default.",
                    suitability.element.id,
                ))
                continue
            if suitability.status not in {
                ElementStatus.SUPPORTED, ElementStatus.SUPPORTED_WITH_WARNING,
                ElementStatus.REVIEW_REQUIRED,
            }:
                continue
            self._convert_element(suitability, source_index, result, coordinate_transform)
        return result

    def _convert_element(self, suitability: SVGElementSuitability, source_index: int,
                         result: SVGGeometryConversionResult,
                         coordinate_transform: SVGToDMDCoordinateTransform):
        element = suitability.element
        raw_topologies, deferred_code = _raw_topologies(element, self.options)
        if deferred_code:
            result.statistics.elements_deferred += 1
            result.warnings.append(SVGConversionDiagnostic(
                deferred_code, "Rounded rectangle production topology is deferred.", element.id,
            ))
            return
        created_for_element: list[SVGTopologyObject] = []
        deferred_subpaths = 0
        for subpath_index, (local_points, closed, has_curve) in enumerate(raw_topologies):
            if has_curve:
                deferred_subpaths += 1
                result.warnings.append(SVGConversionDiagnostic(
                    "SVG_PATH_CURVE_DEFERRED", "Curved path subpath was not converted in M6.2.",
                    element.id,
                ))
                continue
            topology = self._create_topology(
                element, list(local_points), closed, source_index, subpath_index, result,
                coordinate_transform,
            )
            if topology:
                created_for_element.append(topology)
        if deferred_subpaths and not created_for_element:
            result.statistics.elements_deferred += 1
        if created_for_element:
            key = element.id or f"{element.tag}@{source_index}"
            result.source_element_map.setdefault(key, []).extend(created_for_element)

    def _create_topology(self, element: SVGElement, local_points: list[Point], closed: bool,
                         source_index: int, subpath_index: int,
                         result: SVGGeometryConversionResult,
                         coordinate_transform: SVGToDMDCoordinateTransform) -> SVGTopologyObject | None:
        options = self.options
        points = [coordinate_transform.transform_point(
            element.world_transform, *point, options.units_per_svg_unit,
        ) for point in local_points]
        if options.snap_to_grid:
            points = [(snap_value(x, options.grid_size), snap_value(y, options.grid_size)) for x, y in points]
        points, duplicates = _cleanup_duplicates(points, closed, options.coordinate_tolerance)
        diagnostics: list[SVGConversionDiagnostic] = []
        base = _safe_identifier(element.id or f"{element.tag}_{source_index:03d}")
        topology_id = f"svg_{base}_t{subpath_index:03d}"
        if duplicates:
            code = "SVG_SNAP_COLLAPSE" if options.snap_to_grid else "SVG_DUPLICATE_POINT_REMOVED"
            diagnostic = SVGConversionDiagnostic(
                code, f"Removed {duplicates} duplicate/collapsed consecutive point(s).",
                element.id, topology_id,
            )
            if options.snap_to_grid:
                result.errors.append(diagnostic)
                result.statistics.elements_rejected += 1
                return None
            diagnostics.append(diagnostic)
        if options.simplify_collinear:
            points, removed = _simplify(points, closed, options.coordinate_tolerance)
            if removed:
                diagnostics.append(SVGConversionDiagnostic(
                    "SVG_COLLINEAR_VERTEX_REMOVED", f"Removed {removed} collinear vertex/vertices.",
                    element.id, topology_id,
                ))
        minimum = 3 if closed else 2
        invalid_code = None
        if len(points) < minimum:
            invalid_code = "SVG_SNAP_COLLAPSE" if options.snap_to_grid else "SVG_VERTEX_COLLAPSE"
        elif any(not isfinite(value) for point in points for value in point):
            invalid_code = "SVG_NON_FINITE_VERTEX"
        elif closed and abs(_signed_area(points)) <= options.coordinate_tolerance:
            invalid_code = "SVG_DEGENERATE_TOPOLOGY"
        elif any(_near(points[index], points[(index + 1) % len(points)], options.coordinate_tolerance)
                 for index in range(len(points) if closed else len(points) - 1)):
            invalid_code = "SVG_ZERO_LENGTH_EDGE"
        if invalid_code:
            diagnostic = SVGConversionDiagnostic(
                invalid_code, "Production topology became invalid after conversion.",
                element.id, topology_id,
            )
            result.errors.append(diagnostic)
            result.statistics.elements_rejected += 1
            return None
        if closed and _signed_area(points) < 0:
            points.reverse()
        vertices = [
            Vertex(f"{topology_id}_v{index:03d}", x, y)
            for index, (x, y) in enumerate(points)
        ]
        vertex_map = {vertex.id: vertex for vertex in vertices}
        edge_count = len(vertices) if closed else len(vertices) - 1
        edges = [
            Edge(
                f"{topology_id}_e{index:03d}", vertices[index].id,
                vertices[(index + 1) % len(vertices)].id, vertex_map,
            )
            for index in range(edge_count)
        ]
        if any(edge.length <= options.coordinate_tolerance for edge in edges):
            result.errors.append(SVGConversionDiagnostic(
                "SVG_ZERO_LENGTH_EDGE", "Production topology contains a zero-length Edge.",
                element.id, topology_id,
            ))
            result.statistics.elements_rejected += 1
            return None
        diagnostics.append(SVGConversionDiagnostic(
            "SVG_TOPOLOGY_CREATED", "Production Vertex/Edge topology created.",
            element.id, topology_id,
        ))
        topology = SVGTopologyObject(
            element.id, element.tag, element.group_path, topology_id, closed,
            vertices, edges, dict(element.metadata), diagnostics,
            tuple(dict(item) for item in element.group_metadata),
        )
        result.converted_objects.append(topology)
        result.warnings.extend(item for item in diagnostics if item.code != "SVG_TOPOLOGY_CREATED")
        stats = result.statistics
        stats.topology_objects_created += 1
        stats.vertices_created += len(vertices)
        stats.edges_created += len(edges)
        stats.closed_topologies += int(closed)
        stats.open_topologies += int(not closed)
        return topology
