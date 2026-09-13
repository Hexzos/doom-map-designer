"""M7.7 structural-brush and visual-patch companion relationships."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from dmd.core.boundary import ArcSegment, BezierSegment
from dmd.core.config import DEFAULT_PATCH_ALIGNMENT_TOLERANCE, DEFAULT_PATCH_VISUAL_OFFSET
from dmd.core.curve_patch import ParametricCurvePatchAdapter
from dmd.core.patch import PatchDiagnostic, PatchSurface
from dmd.core.shell import StructuralShell


class CurveSurfaceMode(str, Enum):
    BRUSH_ONLY = "BRUSH_ONLY"
    PATCH_ONLY_VISUAL = "PATCH_ONLY_VISUAL"
    HYBRID = "HYBRID"


@dataclass(frozen=True)
class StructuralProxyRelationship:
    source_object_id: str
    source_boundary_path_id: str
    source_segment_id: str
    structural_wall_indices: tuple[int, ...]
    visual_patch_id: str
    corridor_side: str | None = None


@dataclass
class HybridGeometryResult:
    mode: CurveSurfaceMode
    structural_shell: StructuralShell
    patches: list[PatchSurface] = field(default_factory=list)
    relationships: list[StructuralProxyRelationship] = field(default_factory=list)
    diagnostics: list[PatchDiagnostic] = field(default_factory=list)

    @property
    def structural_brush_count(self) -> int:
        return len(self.structural_shell.generate_brushes())

    @property
    def patch_control_point_count(self) -> int:
        return sum(patch.control_point_count for patch in self.patches)


class HybridCurveGenerator:
    def __init__(self, visual_offset: float = DEFAULT_PATCH_VISUAL_OFFSET,
                 alignment_tolerance: float = DEFAULT_PATCH_ALIGNMENT_TOLERANCE):
        if visual_offset < 0 or alignment_tolerance < 0:
            raise ValueError("Patch visual offset and alignment tolerance cannot be negative")
        self.visual_offset = visual_offset
        self.alignment_tolerance = alignment_tolerance
        self.adapter = ParametricCurvePatchAdapter()

    def for_room(self, room, mode: CurveSurfaceMode = CurveSurfaceMode.HYBRID,
                 patch_material: str | None = None, level=None) -> HybridGeometryResult:
        if mode is CurveSurfaceMode.PATCH_ONLY_VISUAL:
            raise ValueError("PATCH_ONLY_VISUAL cannot replace structural Room sealing")
        shell = room.generate_shell(level)  # structural failure is always blocking
        result = HybridGeometryResult(mode, shell)
        if mode is CurveSurfaceMode.BRUSH_ONLY or room.boundary_source is None:
            return result
        vertical = room.vertical_parameters(level)
        bottom, top = vertical.floor_clear_z, vertical.ceiling_clear_z
        for segment in room.boundary_source.segments:
            if not isinstance(segment, (ArcSegment, BezierSegment)):
                continue
            self._append(result, segment, bottom, top, room.name,
                         room.boundary_source.id, patch_material or room.material,
                         self.visual_offset, None)
        return result

    def for_corridor(self, corridor, mode: CurveSurfaceMode = CurveSurfaceMode.HYBRID,
                     patch_material: str | None = None, level=None,
                     sides: tuple[str, ...] = ("LEFT", "RIGHT")) -> HybridGeometryResult:
        if mode is CurveSurfaceMode.PATCH_ONLY_VISUAL:
            raise ValueError("PATCH_ONLY_VISUAL cannot replace structural Corridor sealing")
        shell = corridor.generate_shell(level)
        result = HybridGeometryResult(mode, shell)
        if mode is CurveSurfaceMode.BRUSH_ONLY or corridor.centerline_source is None:
            return result
        vertical = corridor.vertical_parameters(level)
        bottom, top = vertical.floor_clear_z, vertical.ceiling_clear_z
        for segment in corridor.centerline_source.segments:
            if not isinstance(segment, (ArcSegment, BezierSegment)):
                continue
            for side in sides:
                lateral = (corridor.width / 2 - self.visual_offset) * (1 if side == "LEFT" else -1)
                self._append(result, segment, bottom, top, corridor.name,
                             corridor.centerline_source.id, patch_material or corridor.material,
                             lateral, side)
        return result

    def _append(self, result, segment, bottom, top, object_id, path_id,
                material, lateral_offset, side):
        patch_id = f"{object_id}:{segment.id}:{side or 'WALL'}:visual"
        try:
            patch = self.adapter.vertical_wall(
                segment, bottom, top, patch_id=patch_id, material=material,
                lateral_offset=lateral_offset, source_object_id=object_id,
                source_boundary_path_id=path_id,
                purpose=f"hybrid_{(side or 'room_wall').lower()}")
        except (ValueError, TypeError) as exc:
            result.diagnostics.append(PatchDiagnostic(
                "PATCH_GENERATION_FAILED", str(exc), patch_id))
            return
        indices = tuple(record.wall_index for record in result.structural_shell.wall_provenance
                        if record.source_segment_id == segment.id)
        result.patches.append(patch)
        result.relationships.append(StructuralProxyRelationship(
            object_id, path_id, segment.id, indices, patch.id, side))
        if self.visual_offset > self.alignment_tolerance:
            result.diagnostics.append(PatchDiagnostic(
                "PATCH_PROXY_ALIGNMENT_EXCEEDED",
                "Visual offset exceeds configured proxy alignment tolerance.", patch.id))
