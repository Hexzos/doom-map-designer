"""Direct parametric Arc/Bézier to vertical id Tech 4 patch adapter."""

from __future__ import annotations

from math import ceil, hypot, pi

from dmd.core.boundary import ArcSegment, BezierSegment, BoundarySegment
from dmd.core.patch import (
    PatchControlPoint, PatchProvenance, PatchStructuralRole, PatchSurface,
)


def _guided_point(segment: BoundarySegment, t: float, lateral_offset: float):
    point = segment.point_at(t)
    tangent = segment.tangent_at(t)
    return point.x - tangent[1] * lateral_offset, point.y + tangent[0] * lateral_offset


class ParametricCurvePatchAdapter:
    """Build a compact quadratic patch strip without M7.3 linearization."""

    def vertical_wall(
        self, segment: BoundarySegment, bottom_z: float, top_z: float, *,
        patch_id: str | None = None, name: str | None = None,
        material: str = "_emptyname", lateral_offset: float = 0.0,
        source_object_id: str | None = None,
        source_boundary_path_id: str | None = None,
        purpose: str = "visible_curved_wall",
        role: PatchStructuralRole = PatchStructuralRole.STRUCTURAL_PROXY_COMPANION,
    ) -> PatchSurface:
        if not isinstance(segment, (ArcSegment, BezierSegment)):
            raise ValueError("Patch wall adapter supports ArcSegment and BezierSegment")
        if bottom_z >= top_z:
            raise ValueError("Patch wall requires bottom_z below top_z")
        if isinstance(segment, ArcSegment):
            spans = max(1, ceil(abs(segment.sweep_angle or 0) / (pi / 2)))
        else:
            spans = 1 if segment.degree == 2 else 2
        guide = []
        for span in range(spans):
            t0, t2 = span / spans, (span + 1) / spans
            tm = (t0 + t2) / 2
            p0, pm, p2 = (_guided_point(segment, value, lateral_offset)
                          for value in (t0, tm, t2))
            control = (2 * pm[0] - (p0[0] + p2[0]) / 2,
                       2 * pm[1] - (p0[1] + p2[1]) / 2)
            if not guide:
                guide.append(p0)
            guide.extend((control, p2))
        cumulative = [0.0]
        for first, second in zip(guide, guide[1:]):
            cumulative.append(cumulative[-1] + hypot(second[0] - first[0], second[1] - first[1]))
        total = cumulative[-1] or 1.0
        rows = []
        for row_index, z in enumerate((bottom_z, (bottom_z + top_z) / 2, top_z)):
            rows.append([PatchControlPoint(x, y, z, cumulative[index] / total, row_index / 2)
                         for index, (x, y) in enumerate(guide)])
        identifier = patch_id or f"patch:{segment.id}"
        return PatchSurface(
            identifier, name or identifier, material, rows,
            provenance=PatchProvenance(
                source_object_id, source_boundary_path_id, segment.id,
                type(segment).__name__, purpose, {"lateral_offset": lateral_offset}),
            structural_role=role,
        )
