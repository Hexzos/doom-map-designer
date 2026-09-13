from dataclasses import dataclass
from itertools import combinations
from math import cos, isfinite, pi, sin
from pathlib import Path

from dmd.core.footprint import Footprint2D, Vertex, create_circle_footprint
from dmd.core.geometry import Brush, Plane
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid


@dataclass(frozen=True)
class BSPDiagnosticReport:
    name: str
    output_path: Path
    world_brushes: int
    entities: int
    degenerate_brushes: int
    non_finite_planes: int
    coincident_plane_candidates: int
    floor_brush_parts: int = 0
    ceiling_brush_parts: int = 0
    semantic_walls: int = 0
    invalid_decomposition_pieces: int = 0


def _footprint(coordinates) -> Footprint2D:
    return Footprint2D(vertices=[
        Vertex(f"v{index}", x, y) for index, (x, y) in enumerate(coordinates)
    ])


def create_rectangle_project() -> tuple[Project, Room]:
    room = Room("diagnostic_rectangle", 0, 0, 16, 512, 512, 256)
    return Project("BSP Test A", rooms=[room]), room


def create_concave_project() -> tuple[Project, Room]:
    footprint = _footprint([
        (0, 0), (512, 0), (512, 160),
        (160, 160), (160, 512), (0, 512),
    ])
    room = Room.from_footprint("diagnostic_l_room", footprint, z=16, height=192)
    return Project("BSP Test B", rooms=[room]), room


def create_full_project() -> tuple[Project, list[Room], list[Solid]]:
    level = Level("BSP Test C")
    shapes = {
        "triangle_hollow": _footprint([(0, 0), (512, 0), (256, 448)]),
        "l_hollow": _footprint([
            (768, 0), (1280, 0), (1280, 160),
            (928, 160), (928, 512), (768, 512),
        ]),
        "u_hollow": _footprint([
            (1536, 0), (2176, 0), (2176, 512), (2016, 512),
            (2016, 160), (1696, 160), (1696, 512), (1536, 512),
        ]),
    }
    star_points = []
    for index in range(10):
        radius = 256 if index % 2 == 0 else 128
        angle = -pi / 2 + index * pi / 5
        star_points.append((2560 + radius * cos(angle), 256 + radius * sin(angle)))
    shapes["star_hollow"] = _footprint(star_points)
    shapes["circle_hollow"] = create_circle_footprint(3328, 256, 256, 16)
    rooms = [
        Room.from_footprint(name, footprint, z=16, height=192)
        for name, footprint in shapes.items()
    ]
    for room in rooms:
        level.add_room(room)
    solids = [
        Solid(
            "convex_solid",
            _footprint([(3840, 0), (4352, 0), (4352, 512), (3840, 512)]),
            16,
            192,
        ),
        Solid(
            "concave_solid",
            _footprint([
                (4608, 0), (5120, 0), (5120, 160),
                (4768, 160), (4768, 512), (4608, 512),
            ]),
            16,
            192,
        ),
    ]
    for solid in solids:
        level.add_solid(solid)
    return Project("BSP Test C", levels=[level]), rooms, solids


def _cross(first, second):
    return (
        first[1] * second[2] - first[2] * second[1],
        first[2] * second[0] - first[0] * second[2],
        first[0] * second[1] - first[1] * second[0],
    )


def _dot(first, second):
    return sum(a * b for a, b in zip(first, second))


def _brush_vertices(brush: Brush) -> list[tuple[float, float, float]]:
    vertices = set()
    for first, second, third in combinations(brush.planes, 3):
        n1, n2, n3 = (
            (first.a, first.b, first.c),
            (second.a, second.b, second.c),
            (third.a, third.b, third.c),
        )
        n2_cross_n3 = _cross(n2, n3)
        denominator = _dot(n1, n2_cross_n3)
        if abs(denominator) <= 1e-9:
            continue
        n3_cross_n1 = _cross(n3, n1)
        n1_cross_n2 = _cross(n1, n2)
        point = tuple(
            (-first.d * n2_cross_n3[index]
             - second.d * n3_cross_n1[index]
             - third.d * n1_cross_n2[index]) / denominator
            for index in range(3)
        )
        if all(
            plane.a * point[0] + plane.b * point[1] + plane.c * point[2] + plane.d <= 1e-6
            for plane in brush.planes
        ):
            vertices.add(tuple(round(value, 7) for value in point))
    return list(vertices)


def _is_degenerate(brush: Brush) -> bool:
    vertices = _brush_vertices(brush)
    if len(vertices) < 4:
        return True
    spans = [
        max(vertex[axis] for vertex in vertices) - min(vertex[axis] for vertex in vertices)
        for axis in range(3)
    ]
    return any(span <= 1e-7 for span in spans)


def _plane_key(plane: Plane):
    values = (plane.a, plane.b, plane.c, plane.d)
    for value in values[:3]:
        if abs(value) > 1e-9:
            if value < 0:
                values = tuple(-component for component in values)
            break
    return tuple(round(value, 6) for value in values)


def _validate_and_report(
    name: str,
    project: Project,
    output_path: Path,
    room: Room | None = None,
) -> BSPDiagnosticReport:
    brushes = project.generate_brushes()
    non_finite = sum(
        1 for brush in brushes for plane in brush.planes
        if not all(isfinite(value) for value in (plane.a, plane.b, plane.c, plane.d))
    )
    degenerate = sum(_is_degenerate(brush) for brush in brushes)
    plane_owners: dict[tuple, set[int]] = {}
    for brush_index, brush in enumerate(brushes):
        for plane in brush.planes:
            plane_owners.setdefault(_plane_key(plane), set()).add(brush_index)
    coincident = sum(1 for owners in plane_owners.values() if len(owners) > 1)
    if non_finite or degenerate:
        raise ValueError(
            f"Diagnostic {name} contains {degenerate} degenerate brushes and "
            f"{non_finite} non-finite planes"
        )

    Doom3MapExporter().export_project(project, output_path)
    shell = room.generate_shell() if room is not None else None
    invalid_parts = 0
    if room is not None and room._footprint is not None:
        invalid_parts = sum(
            _is_degenerate(brush)
            for brush in [*shell.floor_brushes, *shell.ceiling_brushes]
        )
    return BSPDiagnosticReport(
        name=name,
        output_path=output_path,
        world_brushes=len(brushes),
        # The exported map contains worldspawn plus one player and one light.
        entities=3,
        degenerate_brushes=degenerate,
        non_finite_planes=non_finite,
        coincident_plane_candidates=coincident,
        floor_brush_parts=len(shell.floor_brushes) if shell else 0,
        ceiling_brush_parts=len(shell.ceiling_brushes) if shell else 0,
        semantic_walls=len(shell.wall_brushes) if shell else 0,
        invalid_decomposition_pieces=invalid_parts,
    )


def generate_bsp_isolation_maps(output_directory: str | Path) -> list[BSPDiagnosticReport]:
    output_directory = Path(output_directory)
    rectangle_project, rectangle = create_rectangle_project()
    concave_project, concave = create_concave_project()
    full_project, _, _ = create_full_project()
    return [
        _validate_and_report(
            "A", rectangle_project,
            output_directory / "dmd_m5_1_bsp_test_a_rectangle.map",
            rectangle,
        ),
        _validate_and_report(
            "B", concave_project,
            output_directory / "dmd_m5_1_bsp_test_b_concave.map",
            concave,
        ),
        _validate_and_report(
            "C", full_project,
            output_directory / "dmd_m5_1_bsp_test_c_full.map",
        ),
    ]
