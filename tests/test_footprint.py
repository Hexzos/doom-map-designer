from math import inf, isclose
from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.footprint import (
    Edge,
    Footprint2D,
    UnsupportedGeometryError,
    Vertex,
    is_grid_aligned,
    snap_value,
    snap_vertex,
)
from dmd.objects.room import Room


def rectangle(clockwise: bool = False) -> Footprint2D:
    vertices = [
        Vertex("v0", 0, 0),
        Vertex("v1", 512, 0),
        Vertex("v2", 512, 512),
        Vertex("v3", 0, 512),
    ]
    if clockwise:
        vertices.reverse()
    return Footprint2D(vertices=vertices)


def pentagon(x_offset: float = 0) -> Footprint2D:
    return Footprint2D(vertices=[
        Vertex("v0", x_offset, 128),
        Vertex("v1", x_offset + 128, 0),
        Vertex("v2", x_offset + 512, 0),
        Vertex("v3", x_offset + 512, 512),
        Vertex("v4", x_offset, 512),
    ])


def test_vertex_creation_move_and_non_finite_rejection():
    vertex = Vertex("stable", 0, 16)
    vertex.move_to(32, 48)

    assert vertex.id == "stable"
    assert (vertex.x, vertex.y) == (32, 48)
    with pytest.raises(ValueError, match="finite"):
        Vertex("invalid", inf, 0)


def test_edge_lookup_length_and_direction_follow_vertex_edits():
    footprint = rectangle()
    edge = footprint.get_edge("e0")

    assert edge.start_vertex is footprint.get_vertex("v0")
    assert edge.end_vertex is footprint.get_vertex("v1")
    assert edge.length == 512
    assert edge.direction == (1, 0)
    footprint.move_vertex("v1", 384, 0)
    assert edge.length == 384


def test_rectangle_bounds_center_area_winding_and_convexity():
    footprint = rectangle()

    assert footprint.closed
    assert footprint.edges[-1].end_vertex_id == footprint.edges[0].start_vertex_id
    assert footprint.bounds.width == 512
    assert footprint.bounds.depth == 512
    assert footprint.center.x == footprint.center.y == 256
    assert footprint.signed_area == 512 * 512
    assert footprint.area == 512 * 512
    assert footprint.winding == "counter-clockwise"
    assert footprint.is_convex


def test_clockwise_footprint_is_supported_with_ccw_normalization():
    footprint = rectangle(clockwise=True)

    assert footprint.winding == "clockwise"
    normalized = footprint.normalized_vertices()
    normalized_area = sum(
        a.x * b.y - b.x * a.y
        for a, b in zip(normalized, normalized[1:] + normalized[:1])
    ) / 2
    assert normalized_area > 0


def test_move_edge_moves_both_endpoints_and_adjacent_edges():
    footprint = rectangle()
    footprint.move_edge("e0", 0, 16)

    assert footprint.get_vertex("v0").y == 16
    assert footprint.get_vertex("v1").y == 16
    assert footprint.get_edge("e3").end_vertex.y == 16
    assert footprint.get_edge("e1").start_vertex.y == 16


def test_split_and_remove_vertex_preserve_closed_topology():
    footprint = rectangle()
    footprint.split_edge("e0", "v4")

    assert len(footprint.vertices) == 5
    assert len(footprint.edges) == 5
    assert footprint.edges[-1].end_vertex_id == footprint.edges[0].start_vertex_id
    footprint.remove_vertex("v4")
    assert len(footprint.vertices) == len(footprint.edges) == 4


def test_closed_triangle_cannot_remove_another_vertex():
    footprint = Footprint2D(vertices=[
        Vertex("a", 0, 0), Vertex("b", 64, 0), Vertex("c", 0, 64),
    ])
    with pytest.raises(ValueError, match="at least 3"):
        footprint.remove_vertex("a")


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Footprint2D(vertices=[Vertex("a", 0, 0), Vertex("b", 64, 0)]),
        lambda: Footprint2D(vertices=[
            Vertex("a", 0, 0), Vertex("b", 64, 0), Vertex("c", 64, 0),
        ]),
        lambda: Footprint2D(vertices=[
            Vertex("a", 0, 0), Vertex("b", 0, 0), Vertex("c", 64, 64),
        ]),
        lambda: Footprint2D(
            vertices=[Vertex("a", 0, 0), Vertex("b", 64, 0), Vertex("c", 0, 64)],
            edges=[Edge("e0", "a", "b"), Edge("e1", "c", "b"), Edge("e2", "b", "a")],
        ),
    ],
)
def test_invalid_footprints_are_rejected(factory):
    with pytest.raises(ValueError):
        factory()


def test_self_intersecting_footprint_is_rejected():
    with pytest.raises(ValueError):
        Footprint2D(vertices=[
            Vertex("a", 0, 0), Vertex("b", 128, 128),
            Vertex("c", 0, 128), Vertex("d", 128, 0),
        ])


def test_concave_footprint_is_detected_and_extruded_after_decomposition():
    footprint = Footprint2D(vertices=[
        Vertex("a", 0, 0), Vertex("b", 256, 0), Vertex("c", 128, 128),
        Vertex("d", 256, 256), Vertex("e", 0, 256),
    ])
    room = Room.from_footprint("concave", footprint, z=16, height=256)

    assert not footprint.is_convex
    shell = room.generate_shell()
    assert len(shell.floor_brushes) > 1
    assert len(shell.wall_brushes) == len(footprint.edges)
    assert len(shell.ceiling_brushes) == len(shell.floor_brushes)


def test_grid_helpers_do_not_snap_silently():
    vertex = Vertex("v", 17, 31)
    assert not is_grid_aligned(vertex.x)
    assert snap_value(17) == 16
    snap_vertex(vertex)
    assert (vertex.x, vertex.y) == (16, 32)


def test_convex_pentagon_generates_floor_five_walls_and_ceiling():
    room = Room.from_footprint("pentagon", pentagon(), z=16, height=256)
    shell = room.generate_shell()

    assert len(shell.floor_brushes) == 1
    assert len(shell.wall_brushes) == 5
    assert len(shell.ceiling_brushes) == 1
    assert len(shell.all_brushes()) == 7
    assert any(
        abs(plane.a) > 1e-9 and abs(plane.b) > 1e-9
        for plane in shell.wall_brushes[0].planes
    )


def test_vertex_edit_regenerates_edges_floor_walls_and_ceiling():
    footprint = pentagon()
    room = Room.from_footprint("editable", footprint, z=16, height=256)
    before = [
        [(plane.a, plane.b, plane.c, plane.d) for plane in brush.planes]
        for brush in room.generate_brushes()
    ]
    old_edge_length = footprint.get_edge("e1").length
    old_bounds = footprint.bounds

    footprint.move_vertex("v2", 576, 64)
    after = [
        [(plane.a, plane.b, plane.c, plane.d) for plane in brush.planes]
        for brush in room.generate_brushes()
    ]

    assert footprint.bounds.max_x != old_bounds.max_x
    assert not isclose(footprint.get_edge("e1").length, old_edge_length)
    assert before != after
    assert before[0] != after[0]
    assert before[1] != after[1]
