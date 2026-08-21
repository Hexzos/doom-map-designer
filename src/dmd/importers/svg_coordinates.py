"""Canonical document-level conversion from SVG visual space to DMD XY."""

from dataclasses import dataclass
from enum import Enum

from dmd.importers.svg_importer import SVGDocument, SVGTransform


class SVGOrientationMode(str, Enum):
    PRESERVE_VISUAL = "preserve_visual"


@dataclass(frozen=True)
class SVGCoordinateDiagnostic:
    code: str
    message: str


@dataclass(frozen=True)
class SVGToDMDCoordinateTransform:
    """One post-hierarchy axis conversion shared by linear and curve imports."""

    min_y: float = 0.0
    height: float | None = None
    mode: SVGOrientationMode = SVGOrientationMode.PRESERVE_VISUAL
    reference_source: str | None = None

    @classmethod
    def from_document(cls, document: SVGDocument) -> "SVGToDMDCoordinateTransform":
        if document.view_box is not None:
            return cls(document.view_box.min_y, document.view_box.height,
                       reference_source="viewBox")
        if document.height is not None and document.height.value > 0:
            return cls(0.0, document.height.value, reference_source="height")
        return cls(reference_source=None)

    @property
    def resolved(self) -> bool:
        return self.height is not None

    @property
    def orientation_determinant(self) -> float:
        return -1.0 if self.resolved else 1.0

    @property
    def diagnostic(self) -> SVGCoordinateDiagnostic | None:
        if self.resolved:
            return None
        return SVGCoordinateDiagnostic(
            "SVG_DMD_ORIENTATION_UNRESOLVED",
            "No viewBox or reliable document height exists; legacy SVG coordinates were preserved.",
        )

    def apply_document_point(self, x: float, y: float) -> tuple[float, float]:
        if not self.resolved:
            return x, y
        # Preserve the viewBox interval even when min_y is non-zero.
        return x, 2 * self.min_y + self.height - y

    def apply_document_vector(self, dx: float, dy: float) -> tuple[float, float]:
        return (dx, -dy) if self.resolved else (dx, dy)

    def transform_point(self, hierarchy: SVGTransform, x: float, y: float,
                        scale: float = 1.0) -> tuple[float, float]:
        x, y = hierarchy.apply(x, y)
        x, y = self.apply_document_point(x, y)
        return x * scale, y * scale

    def transform_vector(self, hierarchy: SVGTransform, dx: float, dy: float,
                         scale: float = 1.0) -> tuple[float, float]:
        x = hierarchy.a * dx + hierarchy.c * dy
        y = hierarchy.b * dx + hierarchy.d * dy
        x, y = self.apply_document_vector(x, y)
        return x * scale, y * scale
