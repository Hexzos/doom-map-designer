from dataclasses import dataclass

from dmd.core.analysis import GeometryComplexityAnalyzer, GeometryLimits
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D, UnsupportedGeometryError
from dmd.core.geometry import Brush, create_convex_prism_brush
from dmd.core.vertical import resolve_object_z


@dataclass
class Solid:
    """Filled structural extrusion of a closed 2D Footprint."""

    name: str
    footprint: Footprint2D
    z: float | None
    height: float
    material: str = "_emptyname"
    deck_id: str | None = None
    z_offset: float = 0

    def effective_z(self, level=None) -> float:
        return resolve_object_z(self.z, self.deck_id, self.z_offset, level)

    def outer_bottom_z(self, level=None) -> float:
        return self.effective_z(level)

    def outer_top_z(self, level=None) -> float:
        return self.effective_z(level) + self.height

    def generate_brushes(
        self,
        level=None,
        limits: GeometryLimits | None = None,
    ) -> list[Brush]:
        analysis = GeometryComplexityAnalyzer(limits).analyze(self.footprint, 0)
        if not analysis.solid_supported:
            raise UnsupportedGeometryError(
                "Requested Solid geometry is unsupported. " + "; ".join(analysis.errors)
            )
        z0 = self.effective_z(level)
        return [
            create_convex_prism_brush(
                [(vertex.x, vertex.y) for vertex in part.normalized_vertices()],
                z0,
                z0 + self.height,
                self.material,
            )
            for part in decompose_to_convex(self.footprint)
        ]
