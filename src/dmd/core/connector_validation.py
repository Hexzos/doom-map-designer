"""M8.4.6 deterministic, non-mutating bounds-based connector validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from itertools import combinations
from typing import Iterable

from dmd.core.composite_staircase import CompositeStaircase
from dmd.core.geometry import Brush
from dmd.core.lift import LiftConnector
from dmd.core.moving_platform import MovingPlatformConnector
from dmd.core.straight_staircase import StraightStaircase


VALIDATION_TOLERANCE = 1e-6


class ValidationSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class AnchorRelation(str, Enum):
    INSIDE = "INSIDE"
    ON_BOUNDARY = "ON_BOUNDARY"
    NEAR_BOUNDARY = "NEAR_BOUNDARY"
    OUTSIDE = "OUTSIDE"


@dataclass(frozen=True)
class Bounds3D:
    min_x: float
    max_x: float
    min_y: float
    max_y: float
    min_z: float
    max_z: float

    def overlaps(self, other: "Bounds3D", tolerance: float = VALIDATION_TOLERANCE) -> bool:
        return (min(self.max_x, other.max_x) - max(self.min_x, other.min_x) > tolerance and
                min(self.max_y, other.max_y) - max(self.min_y, other.min_y) > tolerance and
                min(self.max_z, other.max_z) - max(self.min_z, other.min_z) > tolerance)

    def intersection(self, other: "Bounds3D") -> "Bounds3D | None":
        if not self.overlaps(other): return None
        return Bounds3D(max(self.min_x, other.min_x), min(self.max_x, other.max_x),
                        max(self.min_y, other.min_y), min(self.max_y, other.max_y),
                        max(self.min_z, other.min_z), min(self.max_z, other.max_z))

    def contains(self, other: "Bounds3D", tolerance: float = VALIDATION_TOLERANCE) -> bool:
        return (self.min_x-tolerance <= other.min_x and self.max_x+tolerance >= other.max_x and
                self.min_y-tolerance <= other.min_y and self.max_y+tolerance >= other.max_y and
                self.min_z-tolerance <= other.min_z and self.max_z+tolerance >= other.max_z)


@dataclass(frozen=True)
class SpatialObjectBounds:
    object_id: str
    deck_id: str
    bounds: Bounds3D
    structural: bool = True


@dataclass(frozen=True)
class ConnectorDiagnostic:
    severity: ValidationSeverity
    code: str
    connector_id: str
    message: str
    object_id: str | None = None
    path: str | None = None
    bounds: Bounds3D | None = None
    fallback_applied: bool = False
    suggestion: str | None = None
    analysis: str = "BOUND_BASED"


@dataclass(frozen=True)
class ConnectorValidationResult:
    connector_id: str
    connector_type: str
    domain_valid: bool
    host_valid: bool
    spatial_valid: bool
    structural_bounds: Bounds3D
    reserved_bounds: Bounds3D
    diagnostics: tuple[ConnectorDiagnostic, ...]

    @property
    def valid(self):
        return self.domain_valid and self.host_valid and self.spatial_valid and not any(
            item.severity is ValidationSeverity.ERROR for item in self.diagnostics)


@dataclass(frozen=True)
class ConnectorValidationSummary:
    connectors_checked: int
    errors: int
    warnings: int
    info: int
    by_connector_type: dict[str, int]


@dataclass(frozen=True)
class ProjectConnectorValidation:
    results: tuple[ConnectorValidationResult, ...]
    cross_connector_diagnostics: tuple[ConnectorDiagnostic, ...]
    summary: ConnectorValidationSummary


def _solve3(rows):
    (a,b,c,d), (e,f,g,h), (i,j,k,l) = rows
    det = a*(f*k-g*j)-b*(e*k-g*i)+c*(e*j-f*i)
    if abs(det) <= VALIDATION_TOLERANCE: return None
    # Planes use ax+by+cz+d=0; Cramer's rule with RHS -d.
    x = ((-d)*(f*k-g*j)-b*((-h)*k-g*(-l))+c*((-h)*j-f*(-l))) / det
    y = (a*((-h)*k-g*(-l))-(-d)*(e*k-g*i)+c*(e*(-l)-(-h)*i)) / det
    z = (a*(f*(-l)-(-h)*j)-b*(e*(-l)-(-h)*i)+(-d)*(e*j-f*i)) / det
    return x, y, z


def brush_bounds(brush: Brush) -> Bounds3D:
    rows = [(p.a, p.b, p.c, p.d) for p in brush.planes]
    vertices = []
    for triple in combinations(rows, 3):
        point = _solve3(triple)
        if point is not None and all(a*point[0]+b*point[1]+c*point[2]+d <= VALIDATION_TOLERANCE
                                     for a,b,c,d in rows):
            vertices.append(point)
    if not vertices:
        raise ValueError("Cannot derive finite Brush bounds")
    return Bounds3D(min(p[0] for p in vertices), max(p[0] for p in vertices),
                    min(p[1] for p in vertices), max(p[1] for p in vertices),
                    min(p[2] for p in vertices), max(p[2] for p in vertices))


def aggregate_bounds(bounds: Iterable[Bounds3D]) -> Bounds3D:
    values = tuple(bounds)
    if not values: raise ValueError("Cannot aggregate empty bounds")
    return Bounds3D(min(b.min_x for b in values), max(b.max_x for b in values),
                    min(b.min_y for b in values), max(b.max_y for b in values),
                    min(b.min_z for b in values), max(b.max_z for b in values))


def connector_bounds(connector):
    if isinstance(connector, (StraightStaircase, CompositeStaircase)):
        physical = aggregate_bounds(brush_bounds(brush) for brush in connector.generate_brushes())
        # Occupancy is semantic traversal space, not the union of floating
        # tread solids. Preserve the complete source-to-target vertical path.
        anchors = connector.connector.stops
        occupied = Bounds3D(physical.min_x, physical.max_x, physical.min_y, physical.max_y,
                            min(stop.anchor.z for stop in anchors),
                            max(stop.anchor.z for stop in anchors))
        return occupied, occupied
    if isinstance(connector, LiftConnector):
        shaft = connector.shaft
        structural = aggregate_bounds(brush_bounds(brush) for brush in connector.generate_shaft_brushes())
        reserved = Bounds3D(shaft.center_x-shaft.inner_width/2, shaft.center_x+shaft.inner_width/2,
                            shaft.center_y-shaft.inner_depth/2, shaft.center_y+shaft.inner_depth/2,
                            shaft.bottom_z, shaft.top_z)
        return structural, reserved
    if isinstance(connector, MovingPlatformConnector):
        structural = brush_bounds(connector.generate_platform_brushes()[0])
        swept = connector.swept_volume
        return structural, Bounds3D(swept.min_x, swept.max_x, swept.min_y, swept.max_y,
                                    swept.min_z, swept.max_z)
    raise TypeError(f"Unsupported connector validator input: {type(connector).__name__}")


def connector_type_name(connector) -> str:
    return connector.connector.connector_type.value


def anchor_relation(anchor, bounds: Bounds3D, near_tolerance: float = 1.0) -> AnchorRelation:
    coordinates = (anchor.x, anchor.y, anchor.z)
    lows = (bounds.min_x, bounds.min_y, bounds.min_z); highs = (bounds.max_x, bounds.max_y, bounds.max_z)
    if all(low-VALIDATION_TOLERANCE <= value <= high+VALIDATION_TOLERANCE
           for value, low, high in zip(coordinates, lows, highs)):
        if any(abs(value-low) <= VALIDATION_TOLERANCE or abs(value-high) <= VALIDATION_TOLERANCE
               for value, low, high in zip(coordinates, lows, highs)):
            return AnchorRelation.ON_BOUNDARY
        return AnchorRelation.INSIDE
    if all(low-near_tolerance <= value <= high+near_tolerance for value, low, high in zip(coordinates, lows, highs)):
        return AnchorRelation.NEAR_BOUNDARY
    return AnchorRelation.OUTSIDE


def _diagnostic_sort_key(item: ConnectorDiagnostic):
    order = {ValidationSeverity.ERROR: 0, ValidationSeverity.WARNING: 1, ValidationSeverity.INFO: 2}
    return item.connector_id, order[item.severity], item.code, item.object_id or "", item.path or ""


def validate_connectors(connectors, *, hosts=(), structures=()) -> ProjectConnectorValidation:
    """Validate connectors without mutating semantic objects or generated geometry."""
    connectors = tuple(sorted(connectors, key=lambda item: item.id))
    host_index = {host.object_id: host for host in hosts}
    structures = tuple(sorted(structures, key=lambda item: item.object_id))
    pending = []
    for connector in connectors:
        structural, reserved = connector_bounds(connector)
        diagnostics = [ConnectorDiagnostic(ValidationSeverity.INFO, "VALIDATION_BOUNDS_ONLY", connector.id,
                                           "Spatial analysis uses conservative axis-aligned bounds")]
        host_valid = True
        host_ids = {stop.anchor.host_object_id for stop in connector.connector.stops if stop.anchor.host_object_id}
        for index, stop in enumerate(connector.connector.stops):
            host_id = stop.anchor.host_object_id
            if not host_id: continue
            host = host_index.get(host_id)
            if host is None:
                host_valid = False
                diagnostics.append(ConnectorDiagnostic(ValidationSeverity.ERROR, "CONNECTOR_HOST_NOT_FOUND",
                                   connector.id, "Referenced host does not exist", host_id, f"positions[{index}].host",
                                   suggestion="review host assignment"))
                continue
            if host.deck_id != stop.anchor.deck_id:
                host_valid = False
                diagnostics.append(ConnectorDiagnostic(ValidationSeverity.ERROR, "CONNECTOR_HOST_DECK_MISMATCH",
                                   connector.id, "Anchor Deck differs from host Deck", host_id, f"positions[{index}].deck_id",
                                   host.bounds, suggestion="review host assignment"))
            relation = anchor_relation(stop.anchor, host.bounds)
            if relation is AnchorRelation.OUTSIDE:
                host_valid = False
                diagnostics.append(ConnectorDiagnostic(ValidationSeverity.ERROR, "CONNECTOR_ANCHOR_OUTSIDE_HOST",
                                   connector.id, "Anchor is outside host bounds", host_id, f"positions[{index}].anchor",
                                   host.bounds, suggestion="move connector or review host assignment"))
            else:
                diagnostics.append(ConnectorDiagnostic(ValidationSeverity.INFO, f"CONNECTOR_ANCHOR_{relation.value}_HOST",
                                   connector.id, f"Anchor is {relation.value.lower()} host bounds", host_id,
                                   f"positions[{index}].anchor", host.bounds))
        for item in structures:
            if item.object_id in host_ids or not item.structural: continue
            intersection = reserved.intersection(item.bounds)
            if not intersection: continue
            if isinstance(connector, (StraightStaircase, CompositeStaircase)):
                code, severity = "STAIR_OCCUPANCY_CONFLICT", ValidationSeverity.ERROR
            elif isinstance(connector, LiftConnector):
                code, severity = "LIFT_SHAFT_CONFLICT", ValidationSeverity.ERROR
            else:
                code, severity = "PLATFORM_SWEPT_VOLUME_CONFLICT", ValidationSeverity.WARNING
            diagnostics.append(ConnectorDiagnostic(severity, code, connector.id,
                               "Connector bounds overlap unrelated structural bounds", item.object_id,
                               bounds=intersection, suggestion="move connector or review surrounding structure"))
        pending.append((connector, structural, reserved, host_valid, diagnostics))

    cross = []
    for left, right in combinations(pending, 2):
        a, _, a_reserved, _, _ = left; b, _, b_reserved, _, _ = right
        intersection = a_reserved.intersection(b_reserved)
        if not intersection: continue
        if isinstance(a, LiftConnector) and isinstance(b, LiftConnector):
            severity, code = ValidationSeverity.ERROR, "CONNECTOR_CONNECTOR_CONFLICT"
        else:
            severity, code = ValidationSeverity.WARNING, "CONNECTOR_RESERVED_SPACE_OVERLAP"
        cross.append(ConnectorDiagnostic(severity, code, a.id,
                     f"Reserved space overlaps connector {b.id}", b.id, bounds=intersection,
                     suggestion="review connector placement"))

    cross = sorted(cross, key=_diagnostic_sort_key)
    results = []
    for connector, structural, reserved, host_valid, diagnostics in pending:
        own_cross = [item for item in cross if item.connector_id == connector.id or item.object_id == connector.id]
        all_diagnostics = tuple(sorted(diagnostics + own_cross, key=_diagnostic_sort_key))
        spatial_valid = not any(item.severity is ValidationSeverity.ERROR for item in all_diagnostics
                                if item.code not in ("CONNECTOR_HOST_NOT_FOUND", "CONNECTOR_HOST_DECK_MISMATCH",
                                                     "CONNECTOR_ANCHOR_OUTSIDE_HOST"))
        results.append(ConnectorValidationResult(connector.id, connector_type_name(connector), True,
                                                 host_valid, spatial_valid, structural, reserved, all_diagnostics))
    all_diagnostics = [item for result in results for item in result.diagnostics]
    counts = {severity: sum(item.severity is severity for item in all_diagnostics)
              for severity in ValidationSeverity}
    types = {kind: sum(result.connector_type == kind for result in results)
             for kind in sorted({result.connector_type for result in results})}
    summary = ConnectorValidationSummary(len(results), counts[ValidationSeverity.ERROR],
                                         counts[ValidationSeverity.WARNING], counts[ValidationSeverity.INFO], types)
    return ProjectConnectorValidation(tuple(results), tuple(cross), summary)
