"""Editor-facing SVG authoring and non-destructive Assembly preview adapters."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
import copy

from dmd.project.model import DMDProject, ImportSession, ImportState, SemanticObject
from dmd.project.validation import DmdValidationError, validate_project


SEMANTIC_TYPES = (
    "ROOM", "CORRIDOR", "SOLID", "OPENING", "DOOR", "STAIR", "LIFT",
    "MOVING_PLATFORM", "VERTICAL_CONNECTOR", "CRAWLSPACE", "SHAFT", "VOID", "REFERENCE",
)
AREA_TYPES = frozenset({"ROOM", "CORRIDOR", "SOLID", "CRAWLSPACE", "SHAFT", "VOID"})
VOLUME_TYPES = frozenset({"ROOM", "CORRIDOR", "SOLID", "CRAWLSPACE", "SHAFT"})
TRANSITION_TYPES = frozenset({"OPENING", "DOOR"})
CONNECTOR_TYPES = frozenset({"STAIR", "LIFT", "MOVING_PLATFORM", "VERTICAL_CONNECTOR"})
CONSTRUCTION_TYPES = ("AUTO", "HOLLOW", "SOLID")
from dmd.core.canonical_scale import RECOMMENDED_CEILING_HEIGHT,RECOMMENDED_CORRIDOR_WIDTH,room_scale_classification

CORRIDOR_CLEAR_WIDTH_WARNING = RECOMMENDED_CORRIDOR_WIDTH


def semantic_assignment_error(obj: SemanticObject, kind: str) -> str | None:
    """Return the stable M14.13 eligibility error for a semantic assignment."""
    kind = display_kind(kind.upper())
    if kind not in {"REFERENCE", "ROOM", "CORRIDOR", "VERTICAL_CONNECTOR", "SOLID", "VOID"}:
        return "UNSUPPORTED_SEMANTIC_TYPE"
    closed = bool(obj.properties.get("geometry_closed", True))
    points = tuple(obj.footprint)
    if not closed:
        if len(points) < 2:
            return "OPEN_GEOMETRY_REQUIRES_ONE_SEGMENT"
        if kind in {"ROOM", "CORRIDOR", "VERTICAL_CONNECTOR", "VOID"}:
            return f"OPEN_{kind}_BLOCKED"
        return None
    if len({(float(x), float(y)) for x, y in points}) < 3:
        return "CLOSED_GEOMETRY_REQUIRES_THREE_VERTICES"
    return None


def display_kind(kind: str) -> str:
    return "SOLID" if kind == "STRUCTURAL_SOLID" else kind


def stored_kind(kind: str) -> str:
    if kind not in SEMANTIC_TYPES:
        raise ValueError(f"Unsupported semantic type: {kind}")
    return "STRUCTURAL_SOLID" if kind == "SOLID" else kind


def import_for_object(project: DMDProject, obj: SemanticObject) -> ImportSession | None:
    return next((session for session in project.imports if obj.id in session.semantic_object_ids), None)


def object_is_committed(project: DMDProject, obj: SemanticObject) -> bool:
    session = import_for_object(project, obj)
    return bool(session and session.state is ImportState.COMMITTED)


def ensure_authoring_editable(project: DMDProject, obj: SemanticObject) -> None:
    from dmd.project.revisions import effective_authoring_locked
    if any(o.semantic_object_id==obj.id and o.properties.get('room_pair_edit') for o in project.physical_world.objects):
        raise ValueError("Undo the physical room edit before changing this source.")
    if effective_authoring_locked(project, obj):
        raise ValueError("COMMITTED_IMPORT_FROZEN")


class ReadinessStatus(str, Enum):
    RESOLVED = "RESOLVED"
    WARNING = "WARNING"
    BLOCKED = "BLOCKED"
    COMMITTED = "COMMITTED"


@dataclass(frozen=True)
class AuthoringDiagnostic:
    code: str
    severity: str
    object_id: str
    message: str


@dataclass(frozen=True)
class ObjectReadiness:
    object_id: str
    status: ReadinessStatus
    ready: bool
    diagnostics: tuple[AuthoringDiagnostic, ...] = ()


class AuthoringReadinessService:
    """Combines native-project validation with editor readiness requirements."""

    _UNSET=object()
    def evaluate(self, project: DMDProject, obj: SemanticObject, project_validation_error=_UNSET) -> ObjectReadiness:
        diagnostics: list[AuthoringDiagnostic] = []

        def blocked(code: str, message: str) -> None:
            if not any(item.code == code for item in diagnostics):
                diagnostics.append(AuthoringDiagnostic(code, "ERROR", obj.id, message))

        def warning(code: str, message: str) -> None:
            if not any(item.code == code for item in diagnostics):
                diagnostics.append(AuthoringDiagnostic(code, "WARNING", obj.id, message))

        if project_validation_error is self._UNSET:
            try:validate_project(project)
            except DmdValidationError as exc:blocked("PROJECT_VALIDATION",str(exc))
        elif project_validation_error is not None:blocked("PROJECT_VALIDATION",str(project_validation_error))
        kind = display_kind(obj.kind)
        from dmd.project.editable_geometry import EditableGeometryService
        geometry = EditableGeometryService().validate(obj)
        for item in geometry.diagnostics:
            blocked(item.code, item.message)
        if kind not in SEMANTIC_TYPES:
            blocked("UNRESOLVED_SEMANTIC", "Assign a supported semantic type.")
        eligibility = semantic_assignment_error(obj, kind)
        if eligibility:
            blocked(eligibility, "The selected semantic type is not valid for this open/closed geometry.")
        if kind == "REFERENCE":
            blocked("REFERENCE_REQUIRES_SEMANTIC_ASSIGNMENT", "Reference geometry is authoring-only and cannot generate physical construction.")
        if obj.properties.get("semantic_resolved") is False:
            blocked("UNRESOLVED_SEMANTIC", "Semantic review is required.")
        if obj.properties.get("deck_resolved") is False:
            blocked("MISSING_DECK", "Deck assignment is unresolved.")
        if not any(deck.id == obj.deck_id for deck in project.decks):
            blocked("MISSING_DECK", "Deck assignment is missing.")
        if kind in VOLUME_TYPES:
            if obj.construction not in CONSTRUCTION_TYPES:
                blocked("UNRESOLVED_CONSTRUCTION", "Construction must be AUTO, HOLLOW, or SOLID.")
            if not isfinite(obj.height) or obj.height <= 0:
                blocked("INVALID_HEIGHT", "Height must be positive and finite.")
            if not isfinite(obj.thickness) or obj.thickness <= 0:
                blocked("INVALID_THICKNESS", "Thickness must be positive and finite.")
        if kind == "CORRIDOR" and obj.footprint and obj.thickness > 0:
            try:
                from dmd.core.analysis import GeometryComplexityAnalyzer
                from dmd.core.footprint import Footprint2D,Point2D
                footprint=Footprint2D(points=[Point2D(x,y) for x,y in obj.footprint]);width=GeometryComplexityAnalyzer()._minimum_nonadjacent_edge_distance(footprint)
                if width < CORRIDOR_CLEAR_WIDTH_WARNING:
                    warning("CORRIDOR_GAMEPLAY_WIDTH_WARNING",f"Estimated Corridor width is {max(0,width):g} u; below the recommended {CORRIDOR_CLEAR_WIDTH_WARNING:g} u gameplay scale. Brush generation remains allowed.")
            except (ValueError,TypeError):pass
        if kind in {"ROOM","CORRIDOR"} and isfinite(obj.height) and 0<obj.height<RECOMMENDED_CEILING_HEIGHT:
            warning("CEILING_GAMEPLAY_HEIGHT_WARNING",f"Ceiling height is {obj.height:g} u; below the recommended {RECOMMENDED_CEILING_HEIGHT:g} u gameplay scale.")
        if kind=="ROOM" and obj.footprint:
            classification=room_scale_classification(obj.footprint);diagnostics.append(AuthoringDiagnostic("ROOM_AREA_CLASSIFICATION","INFO",obj.id,f"{classification.size_class.value} · {classification.area_m2:.2f} m²"+(" · NARROW" if classification.narrow else "")))
        if not isfinite(obj.base_z):
            blocked("INVALID_BASE_Z", "Base Z must be finite.")
        if obj.properties.get("import_conflict"):
            blocked("IMPORT_CONFLICT", "Resolve the blocking import conflict.")
        session = import_for_object(project, obj)
        if session and (not all(isfinite(value) for value in session.transform.values()) or
                        session.transform.scale_x == 0 or session.transform.scale_y == 0):
            blocked("INVALID_TRANSFORM", "Import transform is invalid.")
        ready = not any(item.severity=="ERROR" for item in diagnostics)
        if object_is_committed(project, obj):
            status = ReadinessStatus.COMMITTED
        else:
            status = ReadinessStatus.WARNING if ready and any(item.severity=="WARNING" for item in diagnostics) else ReadinessStatus.RESOLVED if ready else ReadinessStatus.BLOCKED
        return ObjectReadiness(obj.id, status, ready, tuple(diagnostics))

    def project_diagnostics(self, project: DMDProject) -> tuple[AuthoringDiagnostic, ...]:
        return tuple(item for result in self.evaluate_many(project,project.semantic_world.objects) for item in result.diagnostics)
    def evaluate_many(self,project,objects):
        try:validate_project(project);error=None
        except DmdValidationError as exc:error=exc
        return tuple(self.evaluate(project,obj,error) for obj in objects)


@dataclass(frozen=True)
class AssemblyVolume:
    object_id: str
    name: str
    semantic_type: str
    deck_id: str
    bounds: tuple[float, float, float, float, float, float]
    representation: str
    committed: bool


@dataclass(frozen=True)
class AssemblyScene:
    volumes: tuple[AssemblyVolume, ...]
    diagnostics: tuple[AuthoringDiagnostic, ...]
    deck_ids: tuple[str, ...]
    ready_count: int
    blocked_count: int


class AssemblyPreviewService:
    """Build a lightweight view from authoritative semantic state only."""

    def __init__(self, readiness: AuthoringReadinessService | None = None):
        self.readiness = readiness or AuthoringReadinessService()

    def build(self, project: DMDProject, visible_decks: set[str] | None = None) -> AssemblyScene:
        physical_snapshot = copy.deepcopy(project.physical_world)
        volumes: list[AssemblyVolume] = []
        diagnostics: list[AuthoringDiagnostic] = []
        ready_count = 0
        blocked_count = 0
        for obj,result in zip(project.semantic_world.objects,self.readiness.evaluate_many(project,project.semantic_world.objects)):
            diagnostics.extend(result.diagnostics)
            ready_count += int(result.ready)
            blocked_count += int(not result.ready)
            if not result.ready or (visible_decks is not None and obj.deck_id not in visible_decks):
                continue
            kind = display_kind(obj.kind)
            if kind == "REFERENCE":
                continue
            if not obj.footprint:
                continue
            xs = [point[0] for point in obj.footprint]
            ys = [point[1] for point in obj.footprint]
            if kind in VOLUME_TYPES:
                construction = _resolved_construction(kind, obj.construction)
                representation = "HOLLOW_SHELL" if construction == "HOLLOW" else "SOLID_VOLUME"
                top = obj.base_z + obj.height
            elif kind == "VOID":
                representation, top = "EXCLUSION", obj.base_z
            elif kind in TRANSITION_TYPES:
                representation, top = f"{kind}_MARKER", obj.base_z + max(0, obj.height)
            elif kind in CONNECTOR_TYPES:
                representation, top = "CONNECTOR_VOLUME", obj.base_z + max(0, obj.height)
            else:
                continue
            volumes.append(AssemblyVolume(obj.id, obj.name, kind, obj.deck_id,
                (min(xs), min(ys), obj.base_z, max(xs), max(ys), top), representation,
                object_is_committed(project, obj)))
        diagnostics.extend(_overlap_diagnostics(volumes))
        if project.physical_world != physical_snapshot:
            raise RuntimeError("ASSEMBLY_PREVIEW_MUTATED_PHYSICAL_WORLD")
        deck_ids = tuple(sorted({volume.deck_id for volume in volumes}))
        return AssemblyScene(tuple(volumes), tuple(diagnostics), deck_ids, ready_count, blocked_count)


def _signed_area(points: tuple[tuple[float, float], ...]) -> float:
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in
               zip(points, points[1:] + points[:1])) / 2


def _resolved_construction(kind: str, construction: str) -> str:
    if construction != "AUTO":
        return construction
    return "HOLLOW" if kind in {"ROOM", "CORRIDOR", "CRAWLSPACE", "SHAFT"} else "SOLID"


def _overlap_diagnostics(volumes: list[AssemblyVolume]) -> list[AuthoringDiagnostic]:
    diagnostics = []
    for index, first in enumerate(volumes):
        for second in volumes[index + 1:]:
            a, b = first.bounds, second.bounds
            xy = min(a[3], b[3]) > max(a[0], b[0]) and min(a[4], b[4]) > max(a[1], b[1])
            z = min(a[5], b[5]) > max(a[2], b[2])
            if xy and z:
                diagnostics.append(AuthoringDiagnostic("Z_OVERLAP", "WARNING", first.object_id,
                    f"Preview volume overlaps {second.name} in XY and Z."))
            elif xy and first.deck_id == second.deck_id:
                diagnostics.append(AuthoringDiagnostic("XY_OVERLAP", "WARNING", first.object_id,
                    f"Preview footprint overlaps {second.name} on the same Deck."))
    return diagnostics
