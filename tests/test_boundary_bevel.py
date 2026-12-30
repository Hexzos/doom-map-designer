from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.bevel import (
    BevelDefinition, BevelMode, BevelOperationError, apply_bevel,
    apply_bevels, apply_to_all_compatible_corners, remove_bevel, update_bevel,
)
from dmd.core.boundary import (
    ArcSegment, BezierSegment, BoundaryEvaluationError, BoundaryPath,
    BoundaryPoint, BoundaryProvenance, LinearSegment,
)
from dmd.core.footprint import Footprint2D, Vertex
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def polygon(points):
    return Footprint2D(vertices=[Vertex(f"v{i}", x, y) for i, (x, y) in enumerate(points)])


def rectangle(width=512, height=512):
    return polygon([(0, 0), (width, 0), (width, height), (0, height)])


def path_for(footprint, path_id="path"):
    return BoundaryPath.from_footprint(path_id, footprint)


def definition(corner="v1", mode=BevelMode.CHAMFER, distance=32,
               segments=1, bevel_id="b1"):
    return BevelDefinition(bevel_id, corner, mode, distance, segments)


def coordinates(footprint):
    return [(point.x, point.y) for point in footprint.ordered_vertices]


def test_linear_rectangle_evaluates_equivalent_production_topology():
    original = rectangle()
    evaluated = path_for(original).evaluate()
    assert coordinates(evaluated) == coordinates(original)
    assert [edge.id for edge in evaluated.edges] == [edge.id for edge in original.edges]


def test_non_rectangular_linear_path_is_deterministic_and_preserves_provenance():
    provenance = BoundaryProvenance("manual", "shape-1", source_command="polygon")
    path = BoundaryPath.from_footprint("triangle", polygon([(0, 0), (256, 0), (96, 192)]), provenance)
    assert coordinates(path.evaluate()) == coordinates(path.evaluate())
    assert path.segments[0].provenance == provenance


@pytest.mark.parametrize("kind,code", [
    ("arc", "BOUNDARY_ARC_EVALUATION_DEFERRED"),
    ("bezier", "BOUNDARY_BEZIER_EVALUATION_DEFERRED"),
])
def test_curved_foundation_types_never_fall_back_to_a_line(kind, code):
    a, b = BoundaryPoint("a", 0, 0), BoundaryPoint("b", 128, 0)
    segment = (ArcSegment("curve", a, b, center=BoundaryPoint("c", 64, 64), radius_x=64, radius_y=64)
               if kind == "arc" else
               BezierSegment("curve", a, b, control_points=(BoundaryPoint("control", 64, 64),)))
    path = BoundaryPath("curve-path", [segment], closed=False)
    with pytest.raises(BoundaryEvaluationError) as caught:
        path.evaluate()
    assert caught.value.diagnostic.code == code


def test_single_chamfer_has_one_definition_and_five_vertices():
    path = path_for(rectangle())
    winding = path.evaluate().winding
    apply_bevel(path, definition())
    result = path.evaluate()
    assert len(path.bevel_definitions) == 1
    assert len(result.vertices) == 5
    assert result.winding == winding


def test_four_chamfers_have_eight_vertices_and_valid_hollow():
    path = path_for(rectangle())
    apply_to_all_compatible_corners(path, BevelMode.CHAMFER, 32)
    result = path.evaluate()
    assert len(result.vertices) == 8
    shell = Room.from_footprint("room", result, 16, 256).generate_shell()
    assert len(shell.wall_brushes) == 8
    assert shell.floor_brushes and shell.ceiling_brushes


def test_polygonal_bevel_is_one_definition_and_multiple_linear_segments():
    first, second = path_for(rectangle(), "a"), path_for(rectangle(), "a")
    item = definition(mode=BevelMode.POLYGONAL_BEVEL, segments=4)
    apply_bevel(first, item)
    apply_bevel(second, item)
    assert len(first.bevel_definitions) == 1
    assert len(first.evaluate().vertices) == 8
    assert all(isinstance(segment, LinearSegment) for segment in first.evaluated_segments())
    assert coordinates(first.evaluate()) == coordinates(second.evaluate())


@pytest.mark.parametrize("points,corner", [
    ([(0, 0), (256, 0), (128, 224)], "v1"),
    ([(128, 0), (256, 128), (128, 256), (0, 128)], "v1"),
    ([(64, 0), (192, 0), (256, 112), (192, 224), (64, 224), (0, 112)], "v2"),
])
def test_triangle_rhombus_and_hexagon_support_generic_angles(points, corner):
    path = path_for(polygon(points))
    apply_bevel(path, definition(corner=corner, distance=16))
    path.evaluate().validate()


def test_outer_corner_of_concave_footprint_works_and_inner_corner_is_rejected():
    points = [(0, 0), (384, 0), (384, 128), (128, 128), (128, 384), (0, 384)]
    outer = path_for(polygon(points))
    apply_bevel(outer, definition(corner="v1", distance=24))
    outer.evaluate().validate()
    inner = path_for(polygon(points))
    with pytest.raises(BevelOperationError) as caught:
        apply_bevel(inner, definition(corner="v3", distance=24))
    assert caught.value.diagnostic.code == "BEVEL_CONCAVE_CORNER_UNSUPPORTED"
    assert inner.bevel_definitions == []


def test_collinear_corner_is_rejected():
    path = path_for(polygon([(0, 0), (64, 0), (128, 0), (128, 128), (0, 128)]))
    with pytest.raises(BevelOperationError) as caught:
        apply_bevel(path, definition(corner="v1", distance=8))
    assert caught.value.diagnostic.code == "BEVEL_DEGENERATE_CORNER"


def test_oversized_distance_reports_maximum_without_mutation():
    path = path_for(rectangle(64, 64))
    with pytest.raises(BevelOperationError) as caught:
        apply_bevel(path, definition(distance=60))
    assert caught.value.diagnostic.code == "BEVEL_DISTANCE_TOO_LARGE"
    assert caught.value.diagnostic.requested == 60
    assert caught.value.diagnostic.maximum_safe == 56
    assert path.bevel_definitions == []


def test_neighbor_overlap_and_multi_corner_failure_are_atomic():
    path = path_for(rectangle(64, 64))
    with pytest.raises(BevelOperationError) as caught:
        apply_bevels(path, [
            definition(corner="v0", distance=30, bevel_id="a"),
            definition(corner="v1", distance=30, bevel_id="b"),
        ])
    assert caught.value.diagnostic.code == "BEVEL_OVERLAP"
    assert path.bevel_definitions == []
    with pytest.raises(BevelOperationError):
        apply_bevels(path, [definition(corner="v0", bevel_id="a"),
                             definition(corner="v2", distance=100, bevel_id="bad")])
    assert path.bevel_definitions == []


def test_reevaluation_and_removal_use_source_path():
    path = path_for(rectangle())
    original = coordinates(path.evaluate())
    apply_bevel(path, definition(mode=BevelMode.POLYGONAL_BEVEL, segments=3))
    update_bevel(path, "b1", distance=64, segment_count=5)
    assert path.bevel_definitions[0].id == "b1"
    assert len(path.evaluate().vertices) == 9
    remove_bevel(path, "b1")
    assert path.bevel_definitions == []
    assert coordinates(path.evaluate()) == original


def test_beveled_room_and_solid_use_existing_export_pipeline(tmp_path: Path):
    room_path = path_for(rectangle(), "room")
    apply_bevel(room_path, definition())
    solid_path = path_for(rectangle(256, 256), "solid")
    apply_to_all_compatible_corners(solid_path, BevelMode.CHAMFER, 24)
    room = Room.from_footprint("room", room_path.evaluate(), 16, 256)
    solid = Solid("solid", solid_path.evaluate(), 16, 128)
    output = Doom3MapExporter().export_project(
        Project("m7", levels=[Level("m7", rooms=[room], solids=[solid])]),
        tmp_path / "m7.map",
    )
    text = output.read_text(encoding="utf-8")
    assert text.startswith("Version 2")
    assert '"classname" "worldspawn"' in text
    assert "brushDef3" in text
