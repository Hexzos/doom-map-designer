from pathlib import Path
import math,sys
import pytest
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.deck_import import (DeckAssignmentMode,DeckImportPlanner,ImportResolutionStatus,
    IncomingLayout,VerticalPlacementMode)
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level

def poly(points): return Footprint2D(points=[Point2D(x,y) for x,y in points])
def layout(identifier,x1=0,y1=0,x2=128,y2=128,**kw):
    return IncomingLayout(identifier,(poly(((x1,y1),(x2,y1),(x2,y2),(x1,y2))),),**kw)
def committed(planner,item,**analyze):
    plan=planner.analyze(item,DeckAssignmentMode.AUTO,**analyze); return planner.commit(item,plan)

def test_local_height_uses_only_overlapping_region():
    planner=DeckImportPlanner(Level("scene"))
    committed(planner,layout("local",clear_height=128,structural_thickness=16))
    committed(planner,layout("distant",512,0,640,128,clear_height=256,structural_thickness=16))
    plan=planner.analyze(layout("incoming",32,32,96,96),DeckAssignmentMode.AUTO)
    assert plan.relevant_conflicting_regions==("local",) and plan.proposed_base_z==160

def test_multiple_conflicts_auto_above_uses_highest_relevant_top():
    planner=DeckImportPlanner(Level("scene"))
    committed(planner,layout("a",0,0,96,128,clear_height=128))
    committed(planner,layout("b",64,0,160,128,base_z=64,clear_height=192))
    plan=planner.analyze(layout("both",48,16,112,112),DeckAssignmentMode.AUTO)
    assert plan.relevant_conflicting_regions==("a","b")
    assert plan.proposed_base_z==288 and plan.structural_bounds.min_z==272

def test_disconnected_group_aabb_candidate_but_narrow_phase_no_overlap():
    existing=IncomingLayout("disconnected",(poly(((0,0),(64,0),(64,64),(0,64))),
        poly(((192,0),(256,0),(256,64),(192,64)))))
    planner=DeckImportPlanner(Level("scene")); committed(planner,existing)
    gap=layout("gap",96,16,160,48)
    plan=planner.analyze(gap,DeckAssignmentMode.AUTO)
    relation=plan.xy_relationships[0]
    assert relation.broad_phase_overlap and not relation.narrow_phase_overlap
    assert relation.conflict_interpretation=="POTENTIAL_CONFLICT"
    assert not plan.vertical_placement_required and plan.proposed_target_deck=="deck_1"

def test_l_shaped_aabb_overlap_without_shape_overlap():
    lshape=IncomingLayout("l",(poly(((0,0),(192,0),(192,64),(64,64),(64,192),(0,192))),))
    planner=DeckImportPlanner(Level("scene")); committed(planner,lshape)
    plan=planner.analyze(layout("cutout",96,96,160,160),DeckAssignmentMode.AUTO)
    assert plan.xy_relationships[0].broad_phase_overlap and not plan.xy_relationships[0].narrow_phase_overlap

def test_auto_below_places_complete_extent_below_conflict():
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    incoming=layout("below",32,32,96,96,clear_height=192,structural_thickness=8)
    plan=planner.analyze(incoming,DeckAssignmentMode.AUTO,placement_mode=VerticalPlacementMode.AUTO_BELOW)
    assert plan.proposed_base_z==-216
    assert plan.structural_bounds.max_z==-16
    assert plan.resolution_reason=="DIRECT_STACK_BELOW"

def test_custom_z_large_gap_is_first_class_and_preserved():
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    plan=planner.analyze(layout("high",32,32,96,96),DeckAssignmentMode.AUTO,custom_z=768)
    assert plan.proposed_base_z==768 and plan.vertical_placement_mode is VerticalPlacementMode.CUSTOM_Z
    assert plan.resolution_status is ImportResolutionStatus.RESOLVED

def test_custom_z_collision_is_blocked_and_cannot_commit():
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    incoming=layout("collision",32,32,96,96)
    plan=planner.analyze(incoming,DeckAssignmentMode.AUTO,custom_z=0)
    assert plan.resolution_status is ImportResolutionStatus.BLOCKED and plan.structural_bounds is None
    with pytest.raises(ValueError,match="DECK_IMPORT_BLOCKED"): planner.commit(incoming,plan)

@pytest.mark.parametrize("value",[math.nan,math.inf,-math.inf])
def test_nonfinite_custom_z_is_blocked(value):
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    plan=planner.analyze(layout("bad",32,32,96,96),DeckAssignmentMode.AUTO,custom_z=value)
    assert plan.resolution_status is ImportResolutionStatus.BLOCKED

def test_keep_existing_with_actual_xy_conflict_blocks():
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    incoming=layout("blocked",32,32,96,96)
    plan=planner.analyze(incoming,DeckAssignmentMode.AUTO,placement_mode=VerticalPlacementMode.KEEP_EXISTING)
    assert plan.resolution_status is ImportResolutionStatus.BLOCKED

def test_safe_auto_accept_commits_resolved_above_plan():
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    incoming=layout("above",32,32,96,96); plan=planner.analyze(incoming,DeckAssignmentMode.AUTO)
    record=planner.accept_safe(incoming,plan)
    assert record.base_z==192 and len(planner.level.decks)==2

def test_vertical_resolution_is_deterministic():
    planner=DeckImportPlanner(Level("scene")); committed(planner,layout("existing"))
    incoming=layout("same",32,32,96,96)
    assert planner.analyze(incoming,DeckAssignmentMode.AUTO)==planner.analyze(incoming,DeckAssignmentMode.AUTO)
