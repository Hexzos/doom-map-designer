"""M7.2 adapter from M6 parsed SVG commands to parametric BoundaryPath."""

from dataclasses import dataclass, field
from enum import Enum
from math import acos, atan2, cos, hypot, pi, sin, sqrt

from dmd.core.boundary import (
    ArcSegment, BezierSegment, BoundaryPath, BoundaryPoint,
    BoundaryProvenance, LinearSegment,
)
from dmd.importers.svg_importer import SVGElement, SVGPathCommand
from dmd.importers.svg_coordinates import SVGToDMDCoordinateTransform
from dmd.importers.svg_suitability import ElementStatus, SVGCompatibilityReport


class SVGParametricStatus(str, Enum):
    PARAMETRIC_READY = "parametric_ready"
    CURVE_EVALUATION_DEFERRED = "curve_evaluation_deferred"
    REJECTED = "rejected"


class SVGCurveConversionError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class SVGCurveDiagnostic:
    code: str
    message: str
    source_element_id: str | None = None
    subpath_index: int | None = None
    command_index: int | None = None


@dataclass
class SVGParametricObject:
    source_element_id: str | None
    paths: list[BoundaryPath]
    status: SVGParametricStatus
    diagnostics: list[SVGCurveDiagnostic] = field(default_factory=list)


@dataclass
class SVGParametricImportResult:
    objects: list[SVGParametricObject] = field(default_factory=list)
    diagnostics: list[SVGCurveDiagnostic] = field(default_factory=list)

    @property
    def paths(self) -> list[BoundaryPath]:
        return [path for item in self.objects for path in item.paths]


def _angle(first: tuple[float, float], second: tuple[float, float]) -> float:
    denominator = hypot(*first) * hypot(*second)
    if denominator == 0:
        return 0.0
    value = max(-1.0, min(1.0, (first[0] * second[0] + first[1] * second[1]) / denominator))
    result = acos(value)
    return -result if first[0] * second[1] - first[1] * second[0] < 0 else result


def _arc_center(start: tuple[float, float], end: tuple[float, float], rx: float, ry: float,
                rotation_degrees: float, large_arc: bool, sweep: bool):
    """SVG 2 endpoint arc conversion with mandatory radii correction."""
    rx, ry = abs(rx), abs(ry)
    phi = rotation_degrees * pi / 180 % (2 * pi)
    cosine, sine = cos(phi), sin(phi)
    dx, dy = (start[0] - end[0]) / 2, (start[1] - end[1]) / 2
    x_prime = cosine * dx + sine * dy
    y_prime = -sine * dx + cosine * dy
    scale = x_prime * x_prime / (rx * rx) + y_prime * y_prime / (ry * ry)
    normalized = scale > 1
    if normalized:
        factor = sqrt(scale)
        rx, ry = rx * factor, ry * factor
    numerator = max(0.0, rx * rx * ry * ry - rx * rx * y_prime * y_prime - ry * ry * x_prime * x_prime)
    denominator = rx * rx * y_prime * y_prime + ry * ry * x_prime * x_prime
    coefficient = (0.0 if denominator == 0 else sqrt(numerator / denominator))
    if large_arc == sweep:
        coefficient = -coefficient
    cx_prime = coefficient * rx * y_prime / ry
    cy_prime = -coefficient * ry * x_prime / rx
    center = (
        cosine * cx_prime - sine * cy_prime + (start[0] + end[0]) / 2,
        sine * cx_prime + cosine * cy_prime + (start[1] + end[1]) / 2,
    )
    theta = _angle((1, 0), ((x_prime - cx_prime) / rx, (y_prime - cy_prime) / ry))
    delta = _angle(
        ((x_prime - cx_prime) / rx, (y_prime - cy_prime) / ry),
        ((-x_prime - cx_prime) / rx, (-y_prime - cy_prime) / ry),
    )
    if not sweep and delta > 0:
        delta -= 2 * pi
    elif sweep and delta < 0:
        delta += 2 * pi
    return center, rx, ry, phi, theta, delta, normalized


class SVGCurveAdapter:
    """Preserve SVG curves compactly; it never performs production tessellation."""

    def __init__(self, units_per_svg_unit: float = 1.0,
                 coordinate_transform: SVGToDMDCoordinateTransform | None = None):
        if units_per_svg_unit <= 0:
            raise ValueError("units_per_svg_unit must be positive")
        self.scale = units_per_svg_unit
        self.coordinate_transform = coordinate_transform or SVGToDMDCoordinateTransform()

    @classmethod
    def for_document(cls, document, units_per_svg_unit: float = 1.0) -> "SVGCurveAdapter":
        return cls(units_per_svg_unit, SVGToDMDCoordinateTransform.from_document(document))

    def convert(self, report: SVGCompatibilityReport) -> SVGParametricImportResult:
        result = SVGParametricImportResult()
        adapter = (SVGCurveAdapter.for_document(report.document, self.scale)
                   if report.document else self)
        if adapter.coordinate_transform.diagnostic:
            result.diagnostics.append(SVGCurveDiagnostic(
                adapter.coordinate_transform.diagnostic.code,
                adapter.coordinate_transform.diagnostic.message,
            ))
        for suitability in report.elements:
            if suitability.status is ElementStatus.UNSUPPORTED:
                continue
            element = suitability.element
            if element.tag not in {"path", "rect", "circle", "ellipse"}:
                continue
            try:
                item = adapter.convert_element(element)
            except SVGCurveConversionError as exc:
                diagnostic = SVGCurveDiagnostic(exc.code, str(exc), element.id)
                result.diagnostics.append(diagnostic)
                result.objects.append(SVGParametricObject(
                    element.id, [], SVGParametricStatus.REJECTED, [diagnostic],
                ))
                continue
            except (ValueError, ZeroDivisionError) as exc:
                diagnostic = SVGCurveDiagnostic("SVG_CURVE_TRANSFORM_FAILED", str(exc), element.id)
                result.diagnostics.append(diagnostic)
                result.objects.append(SVGParametricObject(
                    element.id, [], SVGParametricStatus.REJECTED, [diagnostic],
                ))
                continue
            result.objects.append(item)
            result.diagnostics.extend(item.diagnostics)
        return result

    def convert_element(self, element: SVGElement) -> SVGParametricObject:
        if element.tag == "path":
            return self._path(element, element.geometry["commands"])
        if element.tag == "rect" and (element.geometry["rx"] or element.geometry["ry"]):
            return self._rounded_rect(element)
        if element.tag in {"circle", "ellipse"}:
            return self._ellipse(element)
        return SVGParametricObject(element.id, [], SVGParametricStatus.PARAMETRIC_READY)

    def _point(self, element: SVGElement, point: tuple[float, float], point_id: str) -> BoundaryPoint:
        x, y = self.coordinate_transform.transform_point(
            element.world_transform, *point, self.scale,
        )
        return BoundaryPoint(point_id, x, y)

    def _vector(self, element: SVGElement, vector: tuple[float, float]) -> tuple[float, float]:
        return self.coordinate_transform.transform_vector(
            element.world_transform, *vector, self.scale,
        )

    @staticmethod
    def _provenance(element: SVGElement, subpath: int, command_index: int,
                    command: SVGPathCommand) -> BoundaryProvenance:
        return BoundaryProvenance(
            "svg", element.id, f"subpath:{subpath}", command.command,
            {"command_index": command_index, "values": command.values,
             "relative": command.relative},
        )

    def _path(self, element: SVGElement,
              commands: list[SVGPathCommand]) -> SVGParametricObject:
        paths: list[BoundaryPath] = []
        diagnostics: list[SVGCurveDiagnostic] = []
        segments = []
        current = (0.0, 0.0)
        subpath_start = current
        subpath_index = -1
        previous_kind = None
        previous_quad = None
        previous_cubic = None

        def finish(closed=False):
            nonlocal segments
            if not segments:
                return
            path = BoundaryPath(
                f"svg:{element.id or 'path'}:subpath:{subpath_index}", segments, closed,
                BoundaryProvenance("svg", element.id, f"subpath:{subpath_index}"),
            )
            path.normalize_winding_on_evaluate = self.coordinate_transform.resolved
            paths.append(path)
            segments = []

        for command_index, command in enumerate(commands):
            kind, values = command.command.upper(), command.values

            def absolute(x, y):
                return (current[0] + x, current[1] + y) if command.relative else (x, y)

            if kind == "M":
                finish(False)
                subpath_index += 1
                current = absolute(values[0], values[1])
                subpath_start = current
                previous_kind = previous_quad = previous_cubic = None
                continue
            if subpath_index < 0:
                raise ValueError("SVG path command precedes its initial move")
            start_local = current
            start = self._point(element, start_local, f"sp{subpath_index}:c{command_index}:start")
            provenance = self._provenance(element, subpath_index, command_index, command)
            segment_id = f"svg:{element.id or 'path'}:sp{subpath_index}:c{command_index}"
            segment = None
            if kind == "L":
                current = absolute(values[0], values[1])
                segment = LinearSegment(segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance)
            elif kind == "H":
                current = ((current[0] + values[0]) if command.relative else values[0], current[1])
                segment = LinearSegment(segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance)
            elif kind == "V":
                current = (current[0], (current[1] + values[0]) if command.relative else values[0])
                segment = LinearSegment(segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance)
            elif kind == "A":
                rx, ry, rotation, large, sweep, x, y = values
                if large not in (0, 1) or sweep not in (0, 1):
                    raise SVGCurveConversionError(
                        "SVG_ARC_INVALID", "SVG arc flags must each be 0 or 1.",
                    )
                current = absolute(x, y)
                if rx == 0 or ry == 0:
                    segment = LinearSegment(segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance)
                    diagnostics.append(SVGCurveDiagnostic("SVG_ARC_DEGENERATE", "Zero-radius SVG arc reduced to its specified line semantics.", element.id, subpath_index, command_index))
                elif hypot(current[0] - start_local[0], current[1] - start_local[1]) <= 1e-12:
                    diagnostics.append(SVGCurveDiagnostic("SVG_ARC_DEGENERATE", "Coincident-endpoint SVG arc omitted according to SVG semantics.", element.id, subpath_index, command_index))
                else:
                    center, nrx, nry, phi, theta, delta, normalized = _arc_center(
                        start_local, current, rx, ry, rotation, bool(large), bool(sweep),
                    )
                    basis_x = self._vector(element, (nrx * cos(phi), nrx * sin(phi)))
                    basis_y = self._vector(element, (-nry * sin(phi), nry * cos(phi)))
                    center_point = self._point(element, center, f"{segment_id}:center")
                    determinant = ((element.world_transform.a * element.world_transform.d
                                    - element.world_transform.b * element.world_transform.c)
                                   * self.coordinate_transform.orientation_determinant)
                    segment = ArcSegment(
                        segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance,
                        center_point, hypot(*basis_x), hypot(*basis_y), theta, delta,
                        delta * determinant < 0, atan2(basis_x[1], basis_x[0]),
                        basis_x, basis_y, bool(large), bool(sweep),
                    )
                    diagnostics.append(SVGCurveDiagnostic("SVG_CURVE_PRESERVED", "SVG elliptical arc preserved parametrically.", element.id, subpath_index, command_index))
                    if normalized:
                        diagnostics.append(SVGCurveDiagnostic("SVG_ARC_NORMALIZED", "SVG arc radii corrected to reach its endpoint.", element.id, subpath_index, command_index))
            elif kind in {"Q", "T"}:
                if kind == "Q":
                    control = absolute(values[0], values[1])
                    current = absolute(values[2], values[3])
                else:
                    control = ((2 * start_local[0] - previous_quad[0], 2 * start_local[1] - previous_quad[1])
                               if previous_kind in {"Q", "T"} and previous_quad else start_local)
                    current = absolute(values[0], values[1])
                previous_quad = control
                segment = BezierSegment(
                    segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance,
                    (self._point(element, control, f"{segment_id}:control"),),
                )
                diagnostics.append(SVGCurveDiagnostic("SVG_BEZIER_PRESERVED", "Quadratic SVG Bezier preserved parametrically.", element.id, subpath_index, command_index))
            elif kind in {"C", "S"}:
                if kind == "C":
                    first = absolute(values[0], values[1])
                    second = absolute(values[2], values[3])
                    current = absolute(values[4], values[5])
                else:
                    first = ((2 * start_local[0] - previous_cubic[0], 2 * start_local[1] - previous_cubic[1])
                             if previous_kind in {"C", "S"} and previous_cubic else start_local)
                    second = absolute(values[0], values[1])
                    current = absolute(values[2], values[3])
                previous_cubic = second
                segment = BezierSegment(
                    segment_id, start, self._point(element, current, f"{segment_id}:end"), provenance,
                    (self._point(element, first, f"{segment_id}:control1"),
                     self._point(element, second, f"{segment_id}:control2")),
                )
                diagnostics.append(SVGCurveDiagnostic("SVG_BEZIER_PRESERVED", "Cubic SVG Bezier preserved parametrically.", element.id, subpath_index, command_index))
            elif kind == "Z":
                current = subpath_start
                end = self._point(element, current, f"sp{subpath_index}:start")
                if hypot(end.x - start.x, end.y - start.y) > 1e-12:
                    segment = LinearSegment(segment_id, start, end, provenance)
                if segment:
                    segments.append(segment)
                finish(True)
                previous_kind = previous_quad = previous_cubic = None
                continue
            else:
                raise ValueError(f"Unsupported parsed SVG path command: {command.command}")
            if segment is not None:
                segments.append(segment)
            previous_kind = kind
            if kind not in {"Q", "T"}:
                previous_quad = None
            if kind not in {"C", "S"}:
                previous_cubic = None
        finish(False)
        has_curves = any(not isinstance(segment, LinearSegment) for path in paths for segment in path.segments)
        if has_curves:
            diagnostics.append(SVGCurveDiagnostic("SVG_CURVE_EVALUATION_DEFERRED", "Parametric curves require future production tessellation.", element.id))
        return SVGParametricObject(
            element.id, paths,
            SVGParametricStatus.CURVE_EVALUATION_DEFERRED if has_curves else SVGParametricStatus.PARAMETRIC_READY,
            diagnostics,
        )

    def _ellipse(self, element: SVGElement) -> SVGParametricObject:
        geometry = element.geometry
        cx, cy = geometry["cx"], geometry["cy"]
        rx = geometry["r"] if element.tag == "circle" else geometry["rx"]
        ry = geometry["r"] if element.tag == "circle" else geometry["ry"]
        commands = [SVGPathCommand("M", (cx + rx, cy), False)]
        for endpoint in ((cx, cy + ry), (cx - rx, cy), (cx, cy - ry), (cx + rx, cy)):
            commands.append(SVGPathCommand("A", (rx, ry, 0, 0, 1, *endpoint), False))
        commands.append(SVGPathCommand("Z", (), False))
        return self._path(element, commands)

    def _rounded_rect(self, element: SVGElement) -> SVGParametricObject:
        geometry = element.geometry
        x, y, width, height = (geometry[name] for name in ("x", "y", "width", "height"))
        rx, ry = geometry["rx"], geometry["ry"]
        if rx == 0: rx = ry
        if ry == 0: ry = rx
        rx, ry = min(abs(rx), width / 2), min(abs(ry), height / 2)
        commands = [
            SVGPathCommand("M", (x + rx, y), False), SVGPathCommand("L", (x + width - rx, y), False),
            SVGPathCommand("A", (rx, ry, 0, 0, 1, x + width, y + ry), False),
            SVGPathCommand("L", (x + width, y + height - ry), False),
            SVGPathCommand("A", (rx, ry, 0, 0, 1, x + width - rx, y + height), False),
            SVGPathCommand("L", (x + rx, y + height), False),
            SVGPathCommand("A", (rx, ry, 0, 0, 1, x, y + height - ry), False),
            SVGPathCommand("L", (x, y + ry), False),
            SVGPathCommand("A", (rx, ry, 0, 0, 1, x + rx, y), False), SVGPathCommand("Z", (), False),
        ]
        return self._path(element, commands)
