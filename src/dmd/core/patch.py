"""Generic id Tech 4 patch surface model (independent of SVG)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from math import cos, isfinite, sin
from typing import Any


class PatchStructuralRole(str, Enum):
    VISUAL = "VISUAL"
    STRUCTURAL_PROXY_COMPANION = "STRUCTURAL_PROXY_COMPANION"
    DECORATIVE = "DECORATIVE"


@dataclass(frozen=True)
class PatchProvenance:
    source_object_id: str | None = None
    source_boundary_path_id: str | None = None
    source_segment_id: str | None = None
    source_curve_type: str | None = None
    generated_purpose: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PatchControlPoint:
    x: float
    y: float
    z: float
    s: float = 0.0
    t: float = 0.0

    def __post_init__(self):
        if not all(isfinite(value) for value in (self.x, self.y, self.z, self.s, self.t)):
            raise PatchValidationError(PatchDiagnostic(
                "PATCH_INVALID_CONTROL_POINT", "Patch control-point values must be finite."))


@dataclass(frozen=True)
class PatchBounds:
    min_x: float
    max_x: float
    min_y: float
    max_y: float
    min_z: float
    max_z: float


@dataclass(frozen=True)
class PatchDiagnostic:
    code: str
    message: str
    patch_id: str | None = None


class PatchValidationError(ValueError):
    def __init__(self, diagnostic: PatchDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


@dataclass
class PatchSurface:
    id: str
    name: str
    material: str
    control_points: list[list[PatchControlPoint]]
    subdivisions: tuple[int, int] = (0, 0)
    provenance: PatchProvenance | None = None
    structural_role: PatchStructuralRole = PatchStructuralRole.VISUAL
    max_rows: int = 31
    max_columns: int = 31
    max_control_points: int = 961

    def __post_init__(self):
        rows = len(self.control_points)
        columns = len(self.control_points[0]) if rows else 0
        if rows < 3 or columns < 3 or rows % 2 == 0 or columns % 2 == 0 or \
                any(len(row) != columns for row in self.control_points):
            raise PatchValidationError(PatchDiagnostic(
                "PATCH_INVALID_GRID", "Patch grids require consistent odd dimensions of at least 3x3.", self.id))
        if rows > self.max_rows or columns > self.max_columns or rows * columns > self.max_control_points:
            raise PatchValidationError(PatchDiagnostic(
                "PATCH_COMPLEXITY_LIMIT", "Patch control grid exceeds configured complexity limits.", self.id))
        if not self.material or any(char in self.material for char in '\r\n"'):
            raise PatchValidationError(PatchDiagnostic(
                "PATCH_INVALID_GRID", "Patch material must be a non-empty map-safe string.", self.id))
        if self.structural_role.value == "SEALING_REQUIRED":
            raise PatchValidationError(PatchDiagnostic(
                "PATCH_INVALID_GRID", "Patch surfaces cannot be sealing-required in M7.6.", self.id))

    @property
    def rows(self) -> int:
        return len(self.control_points)

    @property
    def columns(self) -> int:
        return len(self.control_points[0])

    @property
    def control_point_count(self) -> int:
        return self.rows * self.columns

    @property
    def bounds(self) -> PatchBounds:
        points = [point for row in self.control_points for point in row]
        return PatchBounds(min(p.x for p in points), max(p.x for p in points),
                           min(p.y for p in points), max(p.y for p in points),
                           min(p.z for p in points), max(p.z for p in points))

    def transformed(self, *, translate: tuple[float, float, float] = (0, 0, 0),
                    rotate_z: float = 0.0,
                    scale: tuple[float, float, float] = (1, 1, 1)) -> "PatchSurface":
        if not all(isfinite(value) for value in (*translate, rotate_z, *scale)) or 0 in scale:
            raise PatchValidationError(PatchDiagnostic(
                "PATCH_INVALID_CONTROL_POINT", "Patch transform must be finite and non-degenerate.", self.id))
        cosine, sine = cos(rotate_z), sin(rotate_z)
        rows = []
        for row in self.control_points:
            transformed_row = []
            for point in row:
                x, y, z = point.x * scale[0], point.y * scale[1], point.z * scale[2]
                transformed_row.append(PatchControlPoint(
                    x * cosine - y * sine + translate[0],
                    x * sine + y * cosine + translate[1], z + translate[2], point.s, point.t))
            rows.append(transformed_row)
        return replace(self, control_points=rows)
