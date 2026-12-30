"""Conservative pre-generation Brush Safety analysis for semantic authoring."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isclose

from dmd.core.analysis import GeometryComplexityAnalyzer, GeometryLimits
from dmd.core.footprint import Footprint2D, Point2D
from dmd.project.authoring import VOLUME_TYPES, display_kind
from dmd.project.editable_geometry import EditableGeometryService
from dmd.project.model import DMDProject, SemanticObject


class SafetyStatus(str, Enum):
    SAFE = "SAFE"
    WARNING = "WARNING"
    BLOCKED = "BLOCKED"
    NOT_EVALUATED = "NOT_EVALUATED"


class RepresentationStatus(str, Enum):
    DIRECT = "DIRECT"
    DECOMPOSITION_REQUIRED = "DECOMPOSITION_REQUIRED"
    UNSUPPORTED = "UNSUPPORTED"


class ApproximationProfile(str, Enum):
    COARSE = "COARSE"
    STANDARD = "STANDARD"
    FINE = "FINE"
    CUSTOM = "CUSTOM"


@dataclass(frozen=True)
class SafetyDiagnostic:
    code: str
    severity: str
    message: str


@dataclass(frozen=True)
class GridAnalysis:
    finest_required_grid: float
    off_architectural_grid: bool


@dataclass(frozen=True)
class CurveAnalysis:
    present: bool
    profile: ApproximationProfile | None
    fully_evaluated: bool


@dataclass(frozen=True)
class BrushSafetyReport:
    object_id: str
    status: SafetyStatus
    representation: RepresentationStatus
    expected_convex_parts: int
    expected_brush_count: int
    grid: GridAnalysis
    curves: CurveAnalysis
    diagnostics: tuple[SafetyDiagnostic, ...]


class BrushSafetyService:
    def evaluate(self, project: DMDProject, obj: SemanticObject) -> BrushSafetyReport:
        kind = display_kind(obj.kind)
        geometry = EditableGeometryService().validate(obj)
        grid = _grid_analysis(obj.footprint)
        curves = _curve_analysis(obj)
        diagnostics = [SafetyDiagnostic(item.code, "ERROR", item.message) for item in geometry.diagnostics]
        if not geometry.valid:
            return BrushSafetyReport(obj.id, SafetyStatus.BLOCKED, RepresentationStatus.UNSUPPORTED,
                                     0, 0, grid, curves, tuple(diagnostics))
        if kind in {"REFERENCE", "VOID", "OPENING", "DOOR", "STAIR", "LIFT", "MOVING_PLATFORM"}:
            return BrushSafetyReport(obj.id, SafetyStatus.NOT_EVALUATED, RepresentationStatus.DIRECT,
                                     0, 0, grid, curves, ())
        if kind=="SOLID" and not obj.properties.get("geometry_closed",True):
            try:
                from dmd.core.boundary import BoundaryPath,BoundaryPoint,LinearSegment
                from dmd.core.corridor_offset import CorridorOffsetResolver
                points=[BoundaryPoint(f"{obj.id}:p{i}",x,y) for i,(x,y) in enumerate(obj.footprint)]
                path=BoundaryPath(f"{obj.id}:open-solid",[LinearSegment(f"{obj.id}:s{i}",a,b) for i,(a,b) in enumerate(zip(points,points[1:]))],closed=False)
                footprint=CorridorOffsetResolver(minimum_width=1).resolve(path,obj.thickness).footprint
                analysis=GeometryComplexityAnalyzer().analyze(footprint,0)
            except ValueError as exc:
                diagnostic=SafetyDiagnostic("OPEN_SOLID_OFFSET_BLOCKED","ERROR",str(exc));return BrushSafetyReport(obj.id,SafetyStatus.BLOCKED,RepresentationStatus.UNSUPPORTED,0,0,grid,curves,(diagnostic,))
            status=SafetyStatus.SAFE if analysis.solid_supported else SafetyStatus.BLOCKED
            diagnostics=() if analysis.solid_supported else (SafetyDiagnostic("OPEN_SOLID_UNSAFE","ERROR","Resolved Open Solid footprint is not Brush-safe."),)
            return BrushSafetyReport(obj.id,status,RepresentationStatus.DIRECT if analysis.is_convex else RepresentationStatus.DECOMPOSITION_REQUIRED,analysis.estimated_convex_parts,analysis.estimated_solid_brush_count,grid,curves,diagnostics)
        footprint = Footprint2D(points=[Point2D(x, y) for x, y in obj.footprint], closed=True)
        analysis = GeometryComplexityAnalyzer().analyze(footprint, max(obj.thickness, 0))
        hollow = kind in VOLUME_TYPES and (obj.construction == "HOLLOW" or
                 (obj.construction == "AUTO" and kind in {"ROOM", "CORRIDOR", "CRAWLSPACE", "SHAFT"}))
        supported = analysis.hollow_supported if hollow else analysis.solid_supported
        if not supported:
            diagnostics.extend(SafetyDiagnostic("UNSUPPORTED_REPRESENTATION", "ERROR", message)
                               for message in (analysis.errors or analysis.warnings or ["The requested representation is not safely supported."]))
            return BrushSafetyReport(obj.id, SafetyStatus.BLOCKED, RepresentationStatus.UNSUPPORTED,
                    analysis.estimated_convex_parts,
                    analysis.estimated_hollow_brush_count if hollow else analysis.estimated_solid_brush_count,
                    grid, curves, tuple(diagnostics))
        for message in analysis.warnings:
            diagnostics.append(SafetyDiagnostic("GEOMETRY_ADVISORY", "WARNING", message))
        if grid.off_architectural_grid:
            diagnostics.append(SafetyDiagnostic("FINE_GRID_DEPENDENCY", "WARNING",
                f"Geometry requires grid {grid.finest_required_grid:g}; review intentional precision."))
        if curves.present:
            diagnostics.append(SafetyDiagnostic("CURVE_APPROXIMATION", "WARNING",
                "Curved authoring requires an explicit approximation review before generation."))
        representation = RepresentationStatus.DIRECT if analysis.is_convex else RepresentationStatus.DECOMPOSITION_REQUIRED
        if representation is RepresentationStatus.DECOMPOSITION_REQUIRED:
            diagnostics.append(SafetyDiagnostic("DECOMPOSITION_REQUIRED", "WARNING",
                f"The footprint is expected to decompose into {analysis.estimated_convex_parts} convex parts."))
        status = SafetyStatus.WARNING if diagnostics else SafetyStatus.SAFE
        count = analysis.estimated_hollow_brush_count if hollow else analysis.estimated_solid_brush_count
        return BrushSafetyReport(obj.id, status, representation, analysis.estimated_convex_parts,
                                 count, grid, curves, tuple(diagnostics))


def ready_for_brush_proposal(project: DMDProject, obj: SemanticObject) -> bool:
    from dmd.project.authoring import AuthoringReadinessService
    return (AuthoringReadinessService().evaluate(project, obj).ready and
            BrushSafetyService().evaluate(project, obj).status is not SafetyStatus.BLOCKED)


def _grid_analysis(points):
    values = [coordinate for point in points for coordinate in point]
    required = 1.0
    for candidate in (256, 128, 64, 32, 16, 8, 4, 2, 1):
        if all(isclose(value / candidate, round(value / candidate), abs_tol=1e-7) for value in values):
            required = float(candidate); break
    return GridAnalysis(required, required < GeometryLimits().min_edge_length)


def _curve_analysis(obj):
    present = bool(obj.properties.get("curve_segments") or obj.properties.get("radius") or
                   obj.properties.get("curve_approximation_profile"))
    raw = str(obj.properties.get("curve_approximation_profile", "STANDARD")).upper()
    profile = ApproximationProfile.__members__.get(raw, ApproximationProfile.CUSTOM) if present else None
    return CurveAnalysis(present, profile, not present)
