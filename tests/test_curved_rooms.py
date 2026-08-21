from dataclasses import replace
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.boundary import ArcSegment, BezierSegment
from dmd.core.curve_resolution import CurveQuality, CurveResolutionPolicy
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_parametric_rooms import import_svg_parametric_rooms
from dmd.objects.room import (
    CurvedRoomError, ParametricGeometryState, Room,
)


def path_for(source):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    return SVGCurveAdapter().convert_element(parsed.document.elements[0]).paths[0]


def room_for(source, quality=CurveQuality.LOW, wall=8, room_id="room-id"):
    return Room.from_boundary_path(
        "curved", path_for(source), 16, 256,
        CurveResolutionPolicy(quality=quality, min_segment_length=2),
        wall_thickness=wall, room_id=room_id,
        semantic_metadata={"kind": "test"},
    )


def test_rounded_rectangle_room_preserves_source_and_generates_complete_shell():
    room = room_for('<svg><rect width="512" height="256" rx="64" ry="48"/></svg>')
    shell = room.generate_shell()
    assert room.is_parametric and room.boundary_source is not None
    assert room.footprint is room._footprint
    assert shell.floor_brushes and shell.ceiling_brushes
    assert len(shell.wall_brushes) == len(room.footprint.edges)


@pytest.mark.parametrize("shape", [
    '<circle cx="256" cy="256" r="256"/>',
    '<ellipse cx="300" cy="200" rx="300" ry="160"/>',
])
def test_circle_and_ellipse_rooms_have_one_wall_per_evaluated_edge(shape):
    room = room_for(f'<svg>{shape}</svg>')
    shell = room.generate_shell()
    assert len(shell.wall_brushes) == len(room.footprint.edges)
    assert len(shell.wall_provenance) == len(shell.wall_brushes)


def test_mixed_arc_and_bezier_room_uses_existing_hollow():
    room = room_for('<svg><path d="M0 0 L400 0 A80 80 0 0 1 480 80 L480 300 Q240 360 0 300 Z"/></svg>')
    assert any(isinstance(segment, ArcSegment) for segment in room.boundary_source.segments)
    assert any(isinstance(segment, BezierSegment) for segment in room.boundary_source.segments)
    assert room.generate_shell().generate_brushes()


def test_concave_curved_room_reuses_decomposition_without_internal_walls():
    room = room_for('<svg><path d="M0 0 L400 0 Q460 50 400 100 L150 100 L150 320 L0 320 Z"/></svg>', wall=4)
    assert not room.footprint.is_convex
    shell = room.generate_shell()
    assert len(shell.floor_brushes) > 1
    assert len(shell.wall_brushes) == len(room.footprint.edges)


def test_curve_wall_groups_trace_to_source_segment_and_parameter_range():
    room = room_for('<svg><circle cx="256" cy="256" r="256"/></svg>')
    provenance = room.generate_shell().wall_provenance
    curved = [item for item in provenance if item.source_segment_id]
    assert curved
    assert all(item.room_id == "room-id" for item in curved)
    assert all(item.source_t0 is not None and item.source_t1 is not None for item in curved)
    assert len({item.source_segment_id for item in curved}) == 4


def test_resolution_change_preserves_room_identity_and_changes_wall_count():
    room = room_for('<svg><circle cx="512" cy="512" r="512"/></svg>', CurveQuality.LOW, wall=4)
    original_identity = id(room)
    low_count = len(room.footprint.edges)
    room.reevaluate_boundary(CurveResolutionPolicy(
        quality=CurveQuality.HIGH, min_segment_length=2,
    ))
    assert id(room) == original_identity and room.parametric_id == "room-id"
    assert len(room.footprint.edges) > low_count


def test_parametric_edit_reevaluates_but_manual_edit_marks_dirty_only():
    room = room_for('<svg><path d="M0 0 L400 0 Q500 150 400 300 L0 300 Z"/></svg>')
    curve_index = next(i for i, item in enumerate(room.boundary_source.segments)
                       if isinstance(item, BezierSegment))
    curve = room.boundary_source.segments[curve_index]
    old_coordinates = [(vertex.x, vertex.y) for vertex in room.footprint.vertices]
    moved_control = replace(curve.control_points[0], y=curve.control_points[0].y + 80)
    room.boundary_source.segments[curve_index] = replace(curve, control_points=(moved_control,))
    room.reevaluate_boundary()
    assert [(vertex.x, vertex.y) for vertex in room.footprint.vertices] != old_coordinates
    room.footprint.move_vertex(room.footprint.vertices[0].id,
                               room.footprint.vertices[0].x + 1,
                               room.footprint.vertices[0].y)
    room.mark_evaluated_geometry_modified()
    assert room.parametric_geometry_state is ParametricGeometryState.EVALUATED_GEOMETRY_MODIFIED


def test_tight_radius_is_rejected_before_malformed_hollow():
    path = path_for('<svg><rect width="128" height="128" rx="12" ry="12"/></svg>')
    with pytest.raises(CurvedRoomError) as caught:
        Room.from_boundary_path(
            "tight", path, 16, 128,
            CurveResolutionPolicy(quality=CurveQuality.LOW, min_segment_length=1),
            wall_thickness=32,
        )
    assert caught.value.diagnostic.code == "CURVED_ROOM_RADIUS_TOO_SMALL"


def test_self_intersecting_evaluation_is_rejected_atomically():
    path = path_for('<svg><path d="M0 0 C300 300 -100 300 200 0 L0 200 L200 200 Z"/></svg>')
    with pytest.raises(CurvedRoomError) as caught:
        Room.from_boundary_path(
            "cross", path, 16, 128,
            CurveResolutionPolicy(quality=CurveQuality.LOW, min_segment_length=1),
            wall_thickness=4,
        )
    assert caught.value.diagnostic.code in {
        "CURVED_ROOM_SELF_INTERSECTION", "CURVED_ROOM_EVALUATION_INVALID",
    }


def test_open_or_intentional_gap_never_becomes_unsafe_room():
    path = path_for('<svg><path d="M0 0 Q100 100 200 0 L200 200"/></svg>')
    with pytest.raises(CurvedRoomError) as caught:
        Room.from_boundary_path(
            "opening", path, 16, 128,
            semantic_metadata={"data-dmd-type": "opening"},
        )
    assert caught.value.diagnostic.code == "CURVED_ROOM_DEFERRED_OPENING"


def test_svg_curve_preserving_room_import_retains_orientation_and_metadata(tmp_path: Path):
    source = tmp_path / "room.svg"
    source.write_text('''<svg viewBox="0 0 600 600">
      <rect id="top_room" data-dmd-type="room" data-dmd-height="192"
            x="20" y="20" width="400" height="240" rx="48"/>
    </svg>''', encoding="utf-8")
    result = import_svg_parametric_rooms(source, CurveResolutionPolicy(
        quality=CurveQuality.LOW, min_segment_length=2,
    ))
    assert len(result.rooms) == 1
    room = result.rooms[0]
    assert room.boundary_source is not None
    assert room.height == 192
    assert room.semantic_metadata["source_svg_element_id"] == "top_room"
    assert room.interior_bounds.center_y > 300
