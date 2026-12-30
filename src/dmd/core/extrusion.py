from dataclasses import dataclass
from math import hypot

from dmd.core.config import (
    DEFAULT_CEILING_THICKNESS,
    DEFAULT_FLOOR_THICKNESS,
    DEFAULT_WALL_THICKNESS,
)
from dmd.core.analysis import GeometryComplexityAnalyzer, GeometryLimits
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D, UnsupportedGeometryError, Vertex
from dmd.core.geometry import create_convex_prism_brush
from dmd.core.shell import StructuralShell
from dmd.core.vertical import VerticalParameters


@dataclass(frozen=True)
class ExtrusionDefinition:
    """Parameters used to extrude an XY footprint into a hollow shell."""

    base_z: float
    height: float
    wall_thickness: float = DEFAULT_WALL_THICKNESS
    floor_thickness: float = DEFAULT_FLOOR_THICKNESS
    ceiling_thickness: float = DEFAULT_CEILING_THICKNESS

    def __post_init__(self) -> None:
        # Preserve the M7 ``height`` API while enforcing M8 clear-height
        # semantics at the extrusion boundary.
        self.vertical_parameters

    @property
    def clear_height(self) -> float:
        return self.height

    @property
    def vertical_parameters(self) -> VerticalParameters:
        return VerticalParameters(
            self.base_z, self.height, self.floor_thickness,
            self.ceiling_thickness, self.wall_thickness,
        )


def _offset_convex_polygon(
    points: list[tuple[float, float]],
    distance: float,
) -> list[tuple[float, float]]:
    shifted_lines = []
    for start, end in zip(points, points[1:] + points[:1]):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = hypot(dx, dy)
        normal = (dy / length, -dx / length)
        shifted_lines.append((
            (start[0] + normal[0] * distance, start[1] + normal[1] * distance),
            (dx, dy),
        ))

    result = []
    for index, (point_b, direction_b) in enumerate(shifted_lines):
        point_a, direction_a = shifted_lines[index - 1]
        denominator = direction_a[0] * direction_b[1] - direction_a[1] * direction_b[0]
        if abs(denominator) <= 1e-9:
            result.append(point_b)
            continue
        delta = (point_b[0] - point_a[0], point_b[1] - point_a[1])
        scale = (delta[0] * direction_b[1] - delta[1] * direction_b[0]) / denominator
        result.append((
            point_a[0] + scale * direction_a[0],
            point_a[1] + scale * direction_a[1],
        ))
    return result


def mitered_boundary_wall_quad(
    polygon: list[tuple[float, float]] | tuple[tuple[float, float], ...],
    edge_index: int,
    start: tuple[float, float],
    end: tuple[float, float],
    thickness: float,
    epsilon: float = 1e-7,
) -> tuple[tuple[float, float], ...]:
    """Return one inward wall strip with miters only at authored corners.

    A segment introduced inside an authored Edge (opening/shared-boundary cut)
    keeps a square end. This prevents a doorway endpoint from being treated as
    a polygon corner while preserving diagonal joins at the original vertices.
    """
    points=[(float(x),float(y)) for x,y in polygon];count=len(points)
    if count<3 or not 0<=edge_index<count or thickness<=0:raise ValueError("MITER_WALL_INPUT_INVALID")
    signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]));direction=1 if signed>=0 else -1
    def shifted_line(index):
        a,b=points[index],points[(index+1)%count];dx,dy=b[0]-a[0],b[1]-a[1];length=hypot(dx,dy)
        if length<=epsilon:raise ValueError("MITER_WALL_ZERO_EDGE")
        normal=(direction*-dy/length,direction*dx/length)
        return (a[0]+normal[0]*thickness,a[1]+normal[1]*thickness),(dx,dy),normal
    def intersection(first,second,fallback):
        pa,da,_=first;pb,db,_=second;den=da[0]*db[1]-da[1]*db[0]
        if abs(den)<=epsilon:return fallback
        delta=(pb[0]-pa[0],pb[1]-pa[1]);scale=(delta[0]*db[1]-delta[1]*db[0])/den
        return pa[0]+scale*da[0],pa[1]+scale*da[1]
    current=shifted_line(edge_index);normal=current[2];outer_a,outer_b=points[edge_index],points[(edge_index+1)%count]
    inset_start=(start[0]+normal[0]*thickness,start[1]+normal[1]*thickness);inset_end=(end[0]+normal[0]*thickness,end[1]+normal[1]*thickness)
    if hypot(start[0]-outer_a[0],start[1]-outer_a[1])<=epsilon:inset_start=intersection(shifted_line(edge_index-1),current,inset_start)
    if hypot(end[0]-outer_b[0],end[1]-outer_b[1])<=epsilon:inset_end=intersection(current,shifted_line((edge_index+1)%count),inset_end)
    return (start,end,inset_end,inset_start)


def build_hollow_shell(
    footprint: Footprint2D,
    extrusion: ExtrusionDefinition,
    material: str = "_emptyname",
    limits: GeometryLimits | None = None,
) -> StructuralShell:
    """Extrude a feasible closed footprint into a hollow structural shell."""
    analysis = GeometryComplexityAnalyzer(limits).analyze(
        footprint, extrusion.wall_thickness,
    )
    if not analysis.hollow_supported:
        alternative = " Solid extrusion may be supported." if analysis.solid_supported else ""
        details = "; ".join([*analysis.errors, *analysis.warnings])
        raise UnsupportedGeometryError(
            f"Requested Hollow geometry is unsupported. {details}.{alternative}".strip()
        )

    # SVG/DMD footprints are the authoritative physical envelope. Structural
    # thickness grows inward so adjacent exact footprints never invade each
    # other and exported bounds retain source fidelity.
    outer = [(vertex.x, vertex.y) for vertex in footprint.normalized_vertices()]
    inner = _offset_convex_polygon(outer, -extrusion.wall_thickness)
    vertical = extrusion.vertical_parameters
    z0 = vertical.floor_clear_z
    z1 = vertical.ceiling_clear_z
    outer_footprint = Footprint2D(vertices=[
        Vertex(f"outer_{index}", point[0], point[1])
        for index, point in enumerate(outer)
    ])
    floor_parts = decompose_to_convex(outer_footprint)
    floor_brushes = [
        create_convex_prism_brush(
            [(vertex.x, vertex.y) for vertex in part.normalized_vertices()],
            vertical.structural_bottom_z,
            z0,
            material,
        )
        for part in floor_parts
    ]
    ceiling_brushes = [
        create_convex_prism_brush(
            [(vertex.x, vertex.y) for vertex in part.normalized_vertices()],
            z1,
            vertical.structural_top_z,
            material,
        )
        for part in floor_parts
    ]
    # One source Edge remains one wall brush. Adjacent inward offset lines meet
    # at a shared miter point, producing the requested diagonal termination
    # without auxiliary corner brushes.
    walls=[create_convex_prism_brush([outer[index],outer[(index+1)%len(outer)],inner[(index+1)%len(inner)],inner[index]],z0,z1,material) for index in range(len(inner))]
    return StructuralShell(
        floor_brushes=floor_brushes,
        wall_brushes=walls,
        ceiling_brushes=ceiling_brushes,
    )


# M4 compatibility name; the builder now also supports feasible concave input.
build_convex_hollow_shell = build_hollow_shell
