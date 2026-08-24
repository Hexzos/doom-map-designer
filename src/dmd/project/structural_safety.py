"""Conservative seal-continuity and leak-risk readiness checks."""

from __future__ import annotations

from dataclasses import dataclass

from dmd.project.authoring import display_kind
from dmd.project.brush_safety import BrushSafetyService, SafetyDiagnostic, SafetyStatus
from dmd.project.model import DMDProject, SemanticObject


@dataclass(frozen=True)
class SealSafetyReport:
    object_id: str
    status: SafetyStatus
    continuity_evaluated: bool
    diagnostics: tuple[SafetyDiagnostic, ...]


class SealSafetyService:
    def evaluate(self, project: DMDProject, obj: SemanticObject) -> SealSafetyReport:
        kind = display_kind(obj.kind)
        if kind not in {"ROOM", "CORRIDOR", "CRAWLSPACE", "SHAFT", "SOLID"}:
            return SealSafetyReport(obj.id, SafetyStatus.NOT_EVALUATED, False, ())
        brush = BrushSafetyService().evaluate(project, obj)
        diagnostics = list(brush.diagnostics)
        if brush.status is SafetyStatus.BLOCKED:
            return SealSafetyReport(obj.id, SafetyStatus.BLOCKED, True, tuple(diagnostics))
        if obj.properties.get("shell_continuity") is False or obj.properties.get("structural_gaps"):
            diagnostics.append(SafetyDiagnostic("LEAK_RISK", "WARNING",
                "A deliberate shell discontinuity is recorded; this is leak risk, not an engine leak claim."))
        missing = _missing_structural_references(project, obj.id)
        diagnostics.extend(SafetyDiagnostic("BROKEN_STRUCTURAL_RELATIONSHIP", "WARNING", message) for message in missing)
        status = SafetyStatus.WARNING if diagnostics else SafetyStatus.SAFE
        return SealSafetyReport(obj.id, status, True, tuple(diagnostics))


def _missing_structural_references(project, object_id):
    known = {obj.id for obj in project.semantic_world.objects}
    result = []
    for relation in project.semantic_world.relationships:
        values = [relation.get(key) for key in ("source_id", "target_id", "host_id", "opening_id", "connector_id")]
        if object_id in values:
            for value in values:
                if isinstance(value, str) and value not in known:
                    result.append(f"Relationship references missing object {value}.")
    return result
