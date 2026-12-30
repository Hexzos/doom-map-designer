from dataclasses import dataclass, field
from enum import Enum
from math import acos, degrees, hypot

from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D, UnsupportedGeometryError


class GeometryComplexity(Enum):
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class GeometryLimits:
    max_vertices_hollow: int = 64
    max_vertices_solid: int = 128
    min_edge_length: float = 8
    max_convex_parts_hollow: int = 64
    max_convex_parts_solid: int = 128
    max_estimated_brushes: int = 128
    max_circle_segments: int = 64
    allow_self_intersection: bool = False


@dataclass
class GeometryAnalysisResult:
    vertex_count: int
    edge_count: int
    area: float
    is_closed: bool
    is_convex: bool
    is_concave: bool
    has_self_intersections: bool
    minimum_edge_length: float
    minimum_internal_angle: float
    estimated_convex_parts: int
    estimated_hollow_brush_count: int
    estimated_solid_brush_count: int
    wall_overlap_detected: bool
    hollow_supported: bool
    solid_supported: bool
    complexity: GeometryComplexity
    maximum_recommended_wall_thickness: float | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class GeometryComplexityAnalyzer:
    def __init__(self, limits: GeometryLimits | None = None) -> None:
        self.limits = limits or GeometryLimits()

    def analyze(
        self,
        footprint: Footprint2D,
        wall_thickness: float = 16,
    ) -> GeometryAnalysisResult:
        errors: list[str] = []
        warnings: list[str] = []
        try:
            footprint.validate()
            valid = True
        except ValueError as exc:
            valid = False
            errors.append(str(exc))

        edges = footprint.edges
        lengths = []
        for edge in edges:
            try:
                lengths.append(edge.length)
            except ValueError:
                lengths.append(0)
        minimum_edge = min(lengths, default=0)
        if valid and minimum_edge < self.limits.min_edge_length:
            warnings.append("Footprint contains Edges below the recommended minimum length")

        self_intersections = False
        if footprint.closed and edges:
            try:
                self_intersections = footprint._has_self_intersections()
            except ValueError:
                self_intersections = True
        convex = valid and footprint.is_convex
        parts = []
        if valid:
            try:
                parts = decompose_to_convex(footprint)
            except (ValueError, UnsupportedGeometryError) as exc:
                errors.append(str(exc))
                valid = False
        part_count = len(parts)
        minimum_angle = self._minimum_internal_angle(footprint) if valid else 0
        # A chain of short bevel Edges is not a narrow passage. Measuring the
        # distance between its non-adjacent neighbours makes rounded convex
        # corners falsely reject otherwise safe Hollow walls. For convex
        # regions use a conservative minimum projected half-width; retain the
        # channel-distance test for concave regions where actual necks exist.
        clearance = (self._minimum_convex_width(footprint) if convex else
                     self._minimum_nonadjacent_edge_distance(footprint)) if valid else 0
        recommended = clearance / 2 if clearance != float("inf") and clearance > 0 else None
        overlap = bool(valid and recommended is not None and wall_thickness > recommended)
        if overlap:
            warnings.append("Current wall thickness causes overlap; try a smaller value")

        hollow_brushes = len(edges) + 2 * part_count
        solid_brushes = part_count
        solid_supported = bool(
            valid
            and footprint.closed
            and len(footprint.vertices) <= self.limits.max_vertices_solid
            and part_count <= self.limits.max_convex_parts_solid
            and solid_brushes <= self.limits.max_estimated_brushes
        )
        hollow_supported = bool(
            valid
            and footprint.closed
            and not overlap
            and len(footprint.vertices) <= self.limits.max_vertices_hollow
            and part_count <= self.limits.max_convex_parts_hollow
            and hollow_brushes <= self.limits.max_estimated_brushes
        )
        if valid and hollow_brushes > self.limits.max_estimated_brushes:
            errors.append("Estimated Hollow brush count exceeds configured limit")
        if valid and solid_brushes > self.limits.max_estimated_brushes:
            errors.append("Estimated Solid brush count exceeds configured limit")

        if not valid or (not hollow_supported and not solid_supported):
            complexity = GeometryComplexity.UNSUPPORTED
        elif len(footprint.vertices) > 48 or part_count > 32 or hollow_brushes > 96:
            complexity = GeometryComplexity.COMPLEX
        elif not convex or len(footprint.vertices) > 16 or minimum_angle < 30:
            complexity = GeometryComplexity.MODERATE
        else:
            complexity = GeometryComplexity.SIMPLE

        return GeometryAnalysisResult(
            vertex_count=len(footprint.vertices),
            edge_count=len(edges),
            area=footprint.area if valid else 0,
            is_closed=footprint.closed,
            is_convex=convex,
            is_concave=valid and not convex,
            has_self_intersections=self_intersections,
            minimum_edge_length=minimum_edge,
            minimum_internal_angle=minimum_angle,
            estimated_convex_parts=part_count,
            estimated_hollow_brush_count=hollow_brushes,
            estimated_solid_brush_count=solid_brushes,
            wall_overlap_detected=overlap,
            hollow_supported=hollow_supported,
            solid_supported=solid_supported,
            complexity=complexity,
            maximum_recommended_wall_thickness=recommended,
            warnings=warnings,
            errors=errors,
        )

    @staticmethod
    def _minimum_internal_angle(footprint: Footprint2D) -> float:
        vertices = footprint.normalized_vertices()
        angles = []
        for index, vertex in enumerate(vertices):
            previous, following = vertices[index - 1], vertices[(index + 1) % len(vertices)]
            first = (previous.x - vertex.x, previous.y - vertex.y)
            second = (following.x - vertex.x, following.y - vertex.y)
            denominator = hypot(*first) * hypot(*second)
            cosine = max(-1, min(1, (first[0] * second[0] + first[1] * second[1]) / denominator))
            angle = degrees(acos(cosine))
            cross = first[0] * second[1] - first[1] * second[0]
            angles.append(360 - angle if cross > 0 else angle)
        return min(angles)

    @staticmethod
    def _minimum_convex_width(footprint: Footprint2D) -> float:
        vertices=footprint.normalized_vertices();widths=[]
        for edge in footprint.edges:
            dx=edge.end_vertex.x-edge.start_vertex.x;dy=edge.end_vertex.y-edge.start_vertex.y
            length=hypot(dx,dy)
            if length<=1e-9:continue
            normal=(dy/length,-dx/length);values=[vertex.x*normal[0]+vertex.y*normal[1] for vertex in vertices]
            widths.append(max(values)-min(values))
        return min(widths,default=0)

    @staticmethod
    def _minimum_nonadjacent_edge_distance(footprint: Footprint2D) -> float:
        def point_segment_distance(point, start, end) -> float:
            dx, dy = end.x - start.x, end.y - start.y
            length_squared = dx * dx + dy * dy
            ratio = max(0, min(1, (
                (point.x - start.x) * dx + (point.y - start.y) * dy
            ) / length_squared))
            closest = (start.x + ratio * dx, start.y + ratio * dy)
            return hypot(point.x - closest[0], point.y - closest[1])

        edges = footprint.edges
        distances = []
        for i, first in enumerate(edges):
            for j, second in enumerate(edges):
                if j <= i or j == i + 1 or (i == 0 and j == len(edges) - 1):
                    continue
                distances.append(min(
                    point_segment_distance(first.start_vertex, second.start_vertex, second.end_vertex),
                    point_segment_distance(first.end_vertex, second.start_vertex, second.end_vertex),
                    point_segment_distance(second.start_vertex, first.start_vertex, first.end_vertex),
                    point_segment_distance(second.end_vertex, first.start_vertex, first.end_vertex),
                ))
        return min(distances, default=float("inf"))
