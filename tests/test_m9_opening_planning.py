from pathlib import Path
import copy
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.connector_validation import brush_bounds
from dmd.core.level import Level
from dmd.core.opening_planning import *
from dmd.objects.corridor import Corridor
from dmd.objects.opening import Opening, WallSide, split_wall_around_openings
from dmd.objects.room import Room


def room_corridor(*, room_height=192, corridor_height=128, deck="main"):
    room = Room("room", 0, 0, 0, 512, 512, room_height, deck_id=deck)
    corridor = Corridor("corridor", room.bounds.max_x, 160, 0, 192, 384,
                        corridor_height, orientation="x", deck_id=deck)
    return Level("scene", rooms=[room], corridors=[corridor]), room, corridor


def intent(kind=OpeningType.PASSAGE, **kwargs):
    return OpeningIntent("opening", OpeningIntentMode.EXPLICIT, kind,
                         "room", "corridor", **kwargs)


def candidate_and_plan(level, opening_intent=None):
    opening_intent = opening_intent or intent()
    planner = OpeningPlanner(level)
    candidate = planner.discover(opening_intent)[0]
    return planner, candidate, planner.plan(opening_intent, candidate)


@pytest.mark.parametrize("kind", list(OpeningType))
def test_all_opening_types_plan_without_runtime_behavior(kind):
    level, _, _ = room_corridor()
    kwargs = {"sill_height": 32, "height": 64} if kind is OpeningType.WINDOW_SPACE else {}
    planner, candidate, plan = candidate_and_plan(level, intent(kind, **kwargs))
    assert candidate.relationship is OpeningRelationship.TOUCHING
    assert plan.status is OpeningPlanStatus.VALID
    assert not hasattr(plan, "script") and not hasattr(plan, "runtime_entity")


def test_explicit_room_corridor_candidate_is_local_and_inspectable():
    level, _, _ = room_corridor()
    _, candidate, _ = candidate_and_plan(level)
    assert candidate.source_region == "room" and candidate.target_region == "corridor"
    assert candidate.available_width == 192
    assert candidate.available_vertical_interval == (0, 128)
    assert candidate.affected_walls == (WallTarget("room", WallSide.EAST),)
    assert candidate.contact_axis == "x"


def test_auto_discovers_touching_room_corridor_without_mutation():
    level, room, _ = room_corridor()
    before = (copy.deepcopy(room.openings), tuple(level.opening_records))
    candidates = OpeningPlanner(level).discover(OpeningIntent("auto", OpeningIntentMode.AUTO))
    assert len(candidates) == 1
    assert candidates[0].relationship is OpeningRelationship.TOUCHING
    assert (room.openings, tuple(level.opening_records)) == before


def test_disconnected_explicit_blocks_and_auto_ignores():
    level, _, corridor = room_corridor()
    corridor.x += 512
    planner = OpeningPlanner(level); explicit = intent()
    candidate = planner.discover(explicit)[0]
    assert candidate.relationship is OpeningRelationship.DISCONNECTED
    assert planner.plan(explicit, candidate).status is OpeningPlanStatus.BLOCKED
    assert planner.discover(OpeningIntent("auto", OpeningIntentMode.AUTO)) == ()


def test_overlap_is_ambiguous_evidence_not_automatic_csg():
    level, _, corridor = room_corridor()
    corridor.x = 400
    planner = OpeningPlanner(level); opening_intent = intent()
    candidate = planner.discover(opening_intent)[0]
    plan = planner.plan(opening_intent, candidate)
    assert candidate.relationship is OpeningRelationship.OVERLAPPING
    assert plan.status is OpeningPlanStatus.AMBIGUOUS and plan.requires_user_review
    assert planner.preview_csg(plan) == () and level.opening_records == []


def test_shared_height_uses_smaller_local_clear_interval():
    level, _, _ = room_corridor(room_height=192, corridor_height=128)
    _, candidate, plan = candidate_and_plan(level, intent(height=128))
    assert candidate.available_vertical_interval == (0, 128)
    assert plan.height == 128 and plan.status is OpeningPlanStatus.VALID
    _, _, too_tall = candidate_and_plan(level, intent(height=144))
    assert too_tall.status is OpeningPlanStatus.BLOCKED
    assert "OPENING_TOO_TALL" in {item.code for item in too_tall.diagnostics}


def test_different_deck_same_geometry_is_blocked():
    level, _, corridor = room_corridor()
    corridor.deck_id = "other"
    _, _, plan = candidate_and_plan(level)
    assert plan.status is OpeningPlanStatus.BLOCKED
    assert "OPENING_DECK_ISOLATION" in {item.code for item in plan.diagnostics}


@pytest.mark.parametrize("width,height,code", [
    (208, 64, "OPENING_TOO_WIDE"),
    (64, 160, "OPENING_TOO_TALL"),
])
def test_oversized_opening_blocks(width, height, code):
    level, _, _ = room_corridor()
    _, _, plan = candidate_and_plan(level, intent(width=width, height=height))
    assert plan.status is OpeningPlanStatus.BLOCKED
    assert code in {item.code for item in plan.diagnostics}


def test_outside_and_corner_clearance_block_without_clamping():
    level, _, _ = room_corridor()
    _, _, outside = candidate_and_plan(level, intent(width=64, preferred_position=(528, 400)))
    _, _, corner = candidate_and_plan(level, intent(width=184, preferred_position=(528, 256)))
    assert outside.status is OpeningPlanStatus.BLOCKED
    assert "OPENING_OUTSIDE_WALL" in {item.code for item in outside.diagnostics}
    assert corner.status is OpeningPlanStatus.BLOCKED
    assert "OPENING_CORNER_CLEARANCE" in {item.code for item in corner.diagnostics}


def test_door_space_csg_is_left_right_top_convex_positive_and_deterministic():
    level, _, _ = room_corridor(room_height=192, corridor_height=192)
    planner, _, plan = candidate_and_plan(level, intent(OpeningType.DOOR_SPACE, width=128, height=160))
    first = planner.preview_csg(plan); second = planner.preview_csg(plan)
    assert [r.replacement_roles for r in first] == [("LEFT", "RIGHT", "TOP")]
    assert [r.replacement_roles for r in first] == [r.replacement_roles for r in second]
    for brush in first[0].replacement_brushes:
        bounds = brush_bounds(brush)
        assert bounds.max_x > bounds.min_x and bounds.max_y > bounds.min_y and bounds.max_z > bounds.min_z
        assert len(brush.planes) == 6


def test_window_space_csg_includes_bottom():
    level, _, _ = room_corridor(room_height=192, corridor_height=192)
    planner, _, plan = candidate_and_plan(
        level, intent(OpeningType.WINDOW_SPACE, width=128, height=80, sill_height=48))
    assert planner.preview_csg(plan)[0].replacement_roles == ("LEFT", "RIGHT", "TOP", "BOTTOM")


def test_transactional_commit_preserves_original_until_success():
    level, room, _ = room_corridor()
    planner, _, plan = candidate_and_plan(level)
    brushes_before = room.generate_brushes(level)
    results = planner.preview_csg(plan)
    assert results[0].valid and room.openings == {} and room.generate_brushes(level) == brushes_before
    record = planner.commit(plan)
    assert len(room.openings[WallSide.EAST]) == 1
    assert len(level.opening_records) == 1 and record.csg_results[0].valid
    assert room.generate_brushes(level) != brushes_before


def test_blocked_commit_and_failed_csg_do_not_mutate():
    level, room, _ = room_corridor()
    planner, _, blocked = candidate_and_plan(level, intent(width=256))
    before = copy.deepcopy(room.openings)
    with pytest.raises(ValueError, match="OPENING_BLOCKED"):
        planner.commit(blocked)
    assert room.openings == before and level.opening_records == []


def test_multiple_openings_detect_conflict_and_allow_separated_reconstruction():
    level, room, _ = room_corridor(room_height=192, corridor_height=192)
    room.openings[WallSide.EAST] = [Opening("existing", 184, 64, 0, 128)]
    _, _, conflict = candidate_and_plan(level, intent(width=64, preferred_position=(528, 256)))
    assert conflict.status is OpeningPlanStatus.BLOCKED
    assert "OPENING_CONFLICT" in {item.code for item in conflict.diagnostics}
    room.openings[WallSide.EAST].append(Opening("separate", 344, 64, 0, 128))
    fragments = split_wall_around_openings(-16, 528, 0, 192,
        [(room.y + item.offset, item) for item in room.openings[WallSide.EAST]], minimum_separator=8)
    assert fragments and all(f.min_u < f.max_u and f.min_z < f.max_z for f in fragments)
    assert room.generate_brushes(level)


def test_structural_csg_sliver_aborts_with_no_replacements():
    wall = create_box_brush(0, 0, 0, 8, 128, 128)
    cut = CutVolume(Bounds3D(-1, 9, 4, 124, 0, 120))
    result = StructuralOpeningCSG().reconstruct("wall", wall, cut, axis="x", minimum_fragment=8)
    assert result.status is CSGStatus.BLOCKED
    assert result.replacement_brushes == () and result.topology_summary["original_preserved"]


def test_room_room_architecture_identifies_both_owned_walls():
    left = Room("left", 0, 0, 0, 256, 256, 128)
    right = Room("right", 288, 0, 0, 256, 256, 128)
    level = Level("rooms", rooms=[left, right])
    opening_intent = OpeningIntent("rooms", OpeningIntentMode.EXPLICIT,
                                   source_region="left", target_region="right")
    candidate = OpeningPlanner(level).discover(opening_intent)[0]
    assert candidate.relationship is OpeningRelationship.TOUCHING
    assert candidate.affected_walls == (WallTarget("left", WallSide.EAST),
                                        WallTarget("right", WallSide.WEST))


def test_corridor_corridor_candidate_is_semantic_foundation():
    first = Corridor("first", 0, 0, 0, 128, 256, 128, orientation="x")
    second = Corridor("second", 256, 0, 0, 128, 256, 128, orientation="x")
    level = Level("corridors", corridors=[first, second])
    opening_intent = OpeningIntent("corridors", OpeningIntentMode.EXPLICIT,
                                   source_region="first", target_region="second")
    candidate = OpeningPlanner(level).discover(opening_intent)[0]
    assert candidate.relationship is OpeningRelationship.TOUCHING
    assert candidate.affected_walls == ()


def test_curved_or_generic_footprint_opening_is_safely_blocked():
    level, room, corridor = room_corridor()
    corridor._footprint = corridor.footprint
    corridor.source_mode = CorridorSourceMode.CENTERLINE
    planner, candidate, plan = candidate_and_plan(level)
    assert candidate.affected_walls == (WallTarget("room", WallSide.EAST),)
    assert plan.status is OpeningPlanStatus.BLOCKED
    assert "OPENING_CURVED_GEOMETRY_UNSUPPORTED" in {item.code for item in plan.diagnostics}


def test_candidate_and_diagnostic_order_are_deterministic_for_local_groups():
    level, _, _ = room_corridor()
    room2 = Room("room2", 0, 768, 0, 512, 512, 192)
    corridor2 = Corridor("corridor2", room2.bounds.max_x, 928, 0, 192, 384, 128, orientation="x")
    level.rooms.append(room2); level.corridors.append(corridor2)
    planner = OpeningPlanner(level); auto = OpeningIntent("auto", OpeningIntentMode.AUTO)
    first = planner.discover(auto); second = planner.discover(auto)
    assert first == second
    assert [item.candidate_id for item in first] == sorted(item.candidate_id for item in first)


def test_debug_report_covers_required_cases_without_automatic_svg_csg():
    report = json.loads((ROOT / "tests"/"fixtures"/"legacy"/"generated" /
                         "dmd_m9_opening_planning.json").read_text(encoding="utf-8"))
    assert [item["scenario"] for item in report["cases"]] == [
        "room_corridor", "door_space", "window_space", "blocked",
        "ambiguous_overlap", "different_heights", "different_deck_overlap",
        "transaction_abort",
    ]
    assert report["svg_overlap_automatically_performs_csg"] is False
    assert report["gui_dependency"] is False


def test_checkpoint_map_contains_only_minimal_architecture_and_player_start():
    source = (ROOT / "tests"/"fixtures"/"legacy"/"generated" /
              "dmd_m9_opening_integration.map").read_text(encoding="utf-8")
    assert source.count("brushDef3") == 13
    assert source.count('"classname" "info_player_start"') == 1
    assert '"classname" "func_door"' not in source
    assert "script" not in source.lower()
