from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.boundary import BoundaryPath, BoundaryPoint, LinearSegment
from dmd.core.corridor_offset import (
    CorridorCapMode, CorridorJoinMode, CorridorOffsetError,
)
from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_object_materializer import SVGMaterializationDefaults
from dmd.importers.svg_parametric_corridors import import_svg_parametric_corridors
from dmd.objects.corridor import Corridor, CorridorSourceMode


def path_from_svg(d: str, identifier: str = "centerline") -> BoundaryPath:
    parsed = SVGDocumentParser().parse_string(f'<svg><path id="{identifier}" d="{d}"/></svg>')
    assert parsed.ok, parsed.errors
    return SVGCurveAdapter().convert_element(parsed.document.elements[0]).paths[0]


def linear_path(points, identifier="linear"):
    boundary_points = [BoundaryPoint(f"p{i}", *point) for i, point in enumerate(points)]
    return BoundaryPath(identifier, [
        LinearSegment(f"s{i}", boundary_points[i], boundary_points[i + 1])
        for i in range(len(boundary_points) - 1)
    ], closed=False)


def corridor(path, width=64, **kwargs):
    return Corridor.from_centerline("curved", path, width, 0, 128,
        curve_resolution_policy=CurveResolutionPolicy(min_segment_length=1),
        wall_thickness=4, **kwargs)


def test_straight_centerline_matches_expected_rectangle_and_hollow():
    item = corridor(linear_path([(0, 0), (256, 0)]))
    assert item.source_mode is CorridorSourceMode.CENTERLINE
    assert item.footprint.bounds.width == pytest.approx(256)
    assert item.footprint.bounds.depth == pytest.approx(64)
    shell = item.generate_shell()
    assert len(shell.wall_brushes) == 4
    assert shell.floor_brushes and shell.ceiling_brushes


def test_l_shape_miter_and_bevel_are_distinct_and_valid():
    source = linear_path([(0, 0), (128, 0), (128, 128)])
    miter = corridor(source, join_mode=CorridorJoinMode.MITER)
    bevel = corridor(source, join_mode=CorridorJoinMode.BEVEL)
    assert len(miter.footprint.vertices) == 6
    assert len(bevel.footprint.vertices) > len(miter.footprint.vertices)
    assert miter.footprint.area != pytest.approx(bevel.footprint.area)


def test_arbitrary_angle_and_square_caps():
    butt = corridor(linear_path([(0, 0), (120, 60)]))
    square = corridor(linear_path([(0, 0), (120, 60)]), cap_mode=CorridorCapMode.SQUARE)
    assert square.footprint.area == pytest.approx(butt.footprint.area + 64 * 64)


@pytest.mark.parametrize("data", [
    "M128 0 A128 128 0 0 1 0 128",
    "M128 0 A128 128 0 0 1 -128 0",
    "M200 0 A200 90 0 0 1 0 90",
    "M0 0 Q100 150 200 0",
    "M0 0 C60 130 140 -130 220 0",
])
def test_arc_ellipse_quadratic_and_cubic_centerlines(data):
    item = corridor(path_from_svg(data), width=32)
    assert item.footprint.area > 0
    assert item.offset_evaluation.centerline_evaluation.curve_groups
    assert item.generate_brushes()


def test_tight_arc_rejected_for_width():
    with pytest.raises(CorridorOffsetError) as caught:
        corridor(path_from_svg("M24 0 A24 24 0 0 1 0 24"), width=64)
    assert caught.value.diagnostic.code == "CORRIDOR_RADIUS_TOO_SMALL_FOR_WIDTH"


def test_self_intersecting_centerline_rejected():
    with pytest.raises(CorridorOffsetError) as caught:
        corridor(linear_path([(0, 0), (100, 100), (0, 100), (100, 0)]), width=16)
    assert caught.value.diagnostic.code == "CORRIDOR_CENTERLINE_SELF_INTERSECTION"


def test_width_and_centerline_reevaluation_is_deterministic_and_atomic():
    item = corridor(linear_path([(0, 0), (200, 0)]), width=64)
    original = item.footprint
    widened = item.reevaluate_centerline(width=128)
    assert widened.area == pytest.approx(original.area * 2)
    assert item.reevaluate_centerline(width=64).area == pytest.approx(original.area)
    edited = linear_path([(0, 0), (240, 0)], "edited")
    assert item.reevaluate_centerline(centerline=edited).bounds.width == pytest.approx(240)
    last_valid = item.footprint
    with pytest.raises(CorridorOffsetError):
        item.reevaluate_centerline(width=1)
    assert item.footprint is last_valid
    assert item.centerline_source is edited


def test_provenance_covers_both_sides_and_caps():
    item = corridor(path_from_svg("M0 0 C60 100 140 -100 200 0"), width=24)
    sides = {record.side.value for record in item.offset_evaluation.edge_provenance}
    assert sides == {"LEFT", "RIGHT", "START_CAP", "END_CAP"}
    assert all(record.source_centerline_path == item.centerline_source.id
               for record in item.offset_evaluation.edge_provenance)
    assert len(item.generate_shell().wall_provenance) == len(item.footprint.edges)


def test_closed_centerline_is_structurally_deferred():
    source = linear_path([(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)])
    source.closed = True
    with pytest.raises(CorridorOffsetError) as caught:
        corridor(source)
    assert caught.value.diagnostic.code == "CORRIDOR_CLOSED_CENTERLINE_DEFERRED"


def test_reference_svg_imports_five_corridors_with_preserved_orientation():
    result = import_svg_parametric_corridors(
        PROJECT_ROOT / "tests/fixtures/legacy/svg/dmd_m7_5_curved_corridors.svg",
        CurveResolutionPolicy(min_segment_length=4),
        SVGMaterializationDefaults(wall_thickness=8),
    )
    assert result.diagnostics == []
    assert len(result.corridors) == 5
    straight = result.source_corridor_map["corridor-straight"][0]
    assert straight.footprint.bounds.center_y == pytest.approx(800)
    assert straight.centerline_source.provenance.source_id == "corridor-straight"


def test_svg_width_metadata_and_default_are_not_stroke_width(tmp_path):
    source = tmp_path / "corridors.svg"
    source.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 200">'
        '<path id="explicit" data-dmd-type="corridor" data-dmd-corridor-mode="centerline" '
        'data-dmd-width="80" stroke-width="12" d="M0 50 L200 50"/>'
        '<path id="default" data-dmd-type="corridor" data-dmd-corridor-mode="centerline" '
        'stroke-width="20" d="M250 100 L450 100"/></svg>', encoding="utf-8")
    result = import_svg_parametric_corridors(
        source, defaults=SVGMaterializationDefaults(corridor_width=96, wall_thickness=4))
    assert result.diagnostics == []
    assert result.source_corridor_map["explicit"][0].width == 80
    assert result.source_corridor_map["default"][0].width == 96
