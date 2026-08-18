from math import cos, pi, sin
from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.decomposition import (
    decompose_to_convex,
    evaluate_decomposition_quality,
    triangulate_polygon,
    try_merge_convex_parts,
)
from dmd.core.footprint import Footprint2D, Vertex
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def footprint(coordinates):
    return Footprint2D(vertices=[
        Vertex(f"v{index}", x, y) for index, (x, y) in enumerate(coordinates)
    ])


def l_shape():
    return footprint([
        (0, 0), (384, 0), (384, 128), (128, 128), (128, 384), (0, 384),
    ])


def u_shape():
    return footprint([
        (0, 0), (256, 0), (256, 320), (192, 320),
        (192, 96), (64, 96), (64, 320), (0, 320),
    ])


def star_shape():
    coordinates = []
    for index in range(10):
        radius = 256 if index % 2 == 0 else 128
        angle = -pi / 2 + index * pi / 5
        coordinates.append((radius * cos(angle), radius * sin(angle)))
    return footprint(coordinates)


def canonical(parts):
    return sorted(
        tuple(sorted((round(v.x, 8), round(v.y, 8)) for v in part.ordered_vertices))
        for part in parts
    )


def assert_optimized(geometry, expected_initial, expected_optimized):
    initial = triangulate_polygon(geometry)
    optimized = decompose_to_convex(geometry)
    initial_quality = evaluate_decomposition_quality(initial, geometry.area)
    optimized_quality = evaluate_decomposition_quality(optimized, geometry.area)

    assert len(initial) == expected_initial
    assert len(optimized) == expected_optimized
    assert len(optimized) <= len(initial)
    assert all(part.is_convex and part.area > 0 for part in optimized)
    assert sum(part.area for part in optimized) == pytest.approx(geometry.area)
    assert optimized_quality.diagonal_seam_count <= initial_quality.diagonal_seam_count
    assert optimized_quality.area_ratio <= initial_quality.area_ratio
    assert optimized_quality.sliver_count <= initial_quality.sliver_count


def test_l_decomposition_merges_four_triangles_into_two_large_parts():
    assert_optimized(l_shape(), 4, 2)


def test_u_decomposition_merges_six_triangles_into_three_large_parts():
    assert_optimized(u_shape(), 6, 3)


def test_star_decomposition_is_cleaner_without_forcing_one_piece():
    assert_optimized(star_shape(), 8, 5)


def test_concave_solid_uses_optimized_decomposition():
    geometry = l_shape()
    solid = Solid("l_solid", geometry, z=16, height=128)

    assert len(triangulate_polygon(geometry)) == 4
    assert len(solid.generate_brushes()) == 2


def test_convex_inputs_remain_single_piece():
    shapes = [
        footprint([(0, 0), (256, 0), (256, 256), (0, 256)]),
        footprint([(0, 0), (256, 0), (0, 256)]),
        footprint([(0, 64), (64, 0), (192, 0), (256, 64), (128, 256)]),
    ]
    assert all(len(decompose_to_convex(shape)) == 1 for shape in shapes)


def test_decomposition_is_deterministic():
    geometry = star_shape()
    assert canonical(decompose_to_convex(geometry)) == canonical(decompose_to_convex(geometry))


def test_vertex_only_contact_is_not_adjacency():
    first = footprint([(0, 0), (64, 0), (0, 64)])
    second = footprint([(0, 0), (-64, 0), (0, -64)])
    assert try_merge_convex_parts(first, second) is None


def test_hollow_has_no_internal_walls_and_floor_ceiling_plans_match():
    geometry = u_shape()
    shell = Room.from_footprint("u_room", geometry, z=16, height=192).generate_shell()

    assert len(shell.wall_brushes) == len(geometry.edges)
    assert len(shell.floor_brushes) == len(shell.ceiling_brushes) == 3
    floor_sides = [
        [(p.a, p.b, p.d) for p in brush.planes if p.c == 0]
        for brush in shell.floor_brushes
    ]
    ceiling_sides = [
        [(p.a, p.b, p.d) for p in brush.planes if p.c == 0]
        for brush in shell.ceiling_brushes
    ]
    assert floor_sides == ceiling_sides
