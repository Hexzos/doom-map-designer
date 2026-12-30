from math import cos, pi, sin
from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


from dmd.core.analysis import (
    GeometryComplexity,
    GeometryComplexityAnalyzer,
    GeometryLimits,
)
from dmd.core.decomposition import decompose_to_convex
from dmd.core.extrusion import ExtrusionDefinition, build_convex_hollow_shell
from dmd.core.footprint import (
    Footprint2D,
    UnsupportedGeometryError,
    Vertex,
    create_circle_footprint,
)
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def make_footprint(coordinates: list[tuple[float, float]]) -> Footprint2D:
    return Footprint2D(vertices=[
        Vertex(f"v{index}", x, y) for index, (x, y) in enumerate(coordinates)
    ])


def l_shape() -> Footprint2D:
    return make_footprint([
        (0, 0), (384, 0), (384, 128), (128, 128), (128, 384), (0, 384),
    ])


def u_shape(channel_width: float = 128) -> Footprint2D:
    left = (256 - channel_width) / 2
    right = left + channel_width
    return make_footprint([
        (0, 0), (256, 0), (256, 320), (right, 320),
        (right, 96), (left, 96), (left, 320), (0, 320),
    ])


def star(radius_outer: float = 256, radius_inner: float = 128) -> Footprint2D:
    coordinates = []
    for index in range(10):
        radius = radius_outer if index % 2 == 0 else radius_inner
        angle = -pi / 2 + index * pi / 5
        coordinates.append((radius * cos(angle), radius * sin(angle)))
    return make_footprint(coordinates)


@pytest.mark.parametrize(
    ("footprint", "expected_convex"),
    [
        (make_footprint([(0, 0), (256, 0), (256, 256), (0, 256)]), True),
        (make_footprint([(0, 0), (256, 0), (0, 256)]), True),
        (l_shape(), False),
        (u_shape(), False),
        (star(), False),
    ],
)
def test_concavity_classification(footprint: Footprint2D, expected_convex: bool):
    assert footprint.is_convex is expected_convex


@pytest.mark.parametrize("footprint", [l_shape(), u_shape()])
def test_concave_decomposition_is_convex_and_preserves_area(footprint: Footprint2D):
    parts = decompose_to_convex(footprint)

    assert len(parts) > 1
    assert all(part.is_convex and part.area > 0 for part in parts)
    assert sum(part.area for part in parts) == pytest.approx(footprint.area)


def test_complexity_categories_have_meaningful_ordering():
    analyzer = GeometryComplexityAnalyzer()
    simple = analyzer.analyze(make_footprint([(0, 0), (256, 0), (256, 256), (0, 256)]))
    moderate = analyzer.analyze(l_shape())
    complex_result = analyzer.analyze(create_circle_footprint(0, 0, 512, 50))
    invalid = Footprint2D(
        vertices=[
            Vertex("a", 0, 0), Vertex("b", 128, 128),
            Vertex("c", 0, 128), Vertex("d", 128, 0),
        ],
        validate_on_init=False,
    )
    unsupported = analyzer.analyze(invalid)

    assert simple.complexity is GeometryComplexity.SIMPLE
    assert moderate.complexity is GeometryComplexity.MODERATE
    assert complex_result.complexity is GeometryComplexity.COMPLEX
    assert unsupported.complexity is GeometryComplexity.UNSUPPORTED
    assert unsupported.has_self_intersections
    assert not unsupported.hollow_supported
    assert not unsupported.solid_supported


def test_wall_thickness_changes_hollow_but_not_solid_feasibility():
    footprint = u_shape(channel_width=32)
    analyzer = GeometryComplexityAnalyzer()

    thin = analyzer.analyze(footprint, wall_thickness=8)
    thick = analyzer.analyze(footprint, wall_thickness=32)

    assert thin.hollow_supported
    assert not thin.wall_overlap_detected
    assert not thick.hollow_supported
    assert thick.wall_overlap_detected
    assert thick.solid_supported


@pytest.mark.parametrize(
    "coordinates",
    [
        [(0, 0), (256, 0), (128, 224)],
        [(0, 0), (256, 0), (0, 256)],
        [(0, 0), (256, 0), (16, 128)],
    ],
)
def test_valid_triangles_generate_three_walls(coordinates):
    shell = Room.from_footprint(
        "triangle", make_footprint(coordinates), z=16, height=192,
    ).generate_shell()
    assert len(shell.wall_brushes) == 3


def test_degenerate_triangle_is_rejected():
    with pytest.raises(ValueError, match="area"):
        make_footprint([(0, 0), (128, 0), (256, 0)])


def test_circle_approximation_validation_and_limits():
    circle = create_circle_footprint(0, 0, 256, 16)
    assert len(circle.vertices) == len(circle.edges) == 16
    assert circle.is_convex
    with pytest.raises(ValueError, match="radius"):
        create_circle_footprint(0, 0, 0, 16)
    with pytest.raises(ValueError, match="at least 3"):
        create_circle_footprint(0, 0, 256, 2)
    with pytest.raises(ValueError, match="limit"):
        create_circle_footprint(0, 0, 256, 65)


def test_valid_star_hollow_has_boundary_walls_only():
    footprint = star()
    shell = Room.from_footprint("star", footprint, z=16, height=192).generate_shell()

    assert len(shell.wall_brushes) == len(footprint.edges)
    assert len(shell.floor_brushes) > 1
    assert len(shell.ceiling_brushes) == len(shell.floor_brushes)


def test_invalid_tight_star_is_not_silently_generated_as_solid():
    footprint = star(radius_outer=128, radius_inner=48)
    analysis = GeometryComplexityAnalyzer().analyze(footprint, wall_thickness=32)

    assert not analysis.hollow_supported
    assert analysis.solid_supported
    with pytest.raises(UnsupportedGeometryError, match="Requested Hollow"):
        build_convex_hollow_shell(
            footprint,
            ExtrusionDefinition(16, 192, wall_thickness=32),
        )


def test_convex_and_concave_solids_generate_convex_brushes():
    convex = Solid(
        "block", make_footprint([(0, 0), (256, 0), (256, 256), (0, 256)]), 16, 128,
    )
    concave = Solid("l_block", l_shape(), 16, 128)

    assert len(convex.generate_brushes()) == 1
    assert len(concave.generate_brushes()) > 1
    assert len(concave.generate_brushes()) == len(decompose_to_convex(concave.footprint))


def test_brush_limit_rejects_hollow_before_generation():
    limits = GeometryLimits(max_estimated_brushes=5)
    footprint = make_footprint([(0, 0), (256, 0), (256, 256), (0, 256)])
    analysis = GeometryComplexityAnalyzer(limits).analyze(footprint, 16)

    assert not analysis.hollow_supported
    assert analysis.solid_supported
    with pytest.raises(UnsupportedGeometryError, match="brush count"):
        build_convex_hollow_shell(
            footprint,
            ExtrusionDefinition(16, 192),
            limits=limits,
        )
