from pathlib import Path
import copy
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.deck_import import (DecisionProvenance,DeckAssignmentMode,DeckImportPlanner,
    ImportResolutionStatus,IncomingLayout,VerticalPlacementMode,normal_deck_id)
from dmd.core.deck_region import DeckRegion
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level


def rect(identifier,x1=0,y1=0,x2=128,y2=128,**kwargs):
    region=Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])
    return IncomingLayout(identifier,(region,),**kwargs)


def test_empty_project_auto_resolves_deck_1_without_mutation():
    level=Level("empty"); planner=DeckImportPlanner(level); layout=rect("first")
    before=copy.deepcopy(level)
    plan=planner.analyze(layout,DeckAssignmentMode.AUTO)
    assert plan.proposed_target_deck=="deck_1" and plan.proposed_new_deck.name=="Deck 1"
    assert plan.resolution_reason=="EMPTY_PROJECT_DEFAULT" and plan.can_commit
    assert level==before


def test_explicit_existing_and_valid_new_deck():
    level=Level("scene",decks=[DeckRegion("main","Main",320)])
    planner=DeckImportPlanner(level)
    existing=planner.analyze(rect("a"),DeckAssignmentMode.EXPLICIT,"main")
    new=planner.analyze(rect("b"),DeckAssignmentMode.EXPLICIT,"deck_custom")
    assert existing.target_deck_exists and existing.proposed_new_deck is None
    assert not new.target_deck_exists and new.proposed_new_deck.id=="deck_custom"
    assert existing.proposed_base_z==320


def test_commit_explicitly_mutates_decks_and_pre_extrusion_records():
    level=Level("scene"); planner=DeckImportPlanner(level); layout=rect("first")
    plan=planner.analyze(layout,DeckAssignmentMode.AUTO)
    committed=planner.commit(layout,plan)
    assert [deck.id for deck in level.decks]==["deck_1"]
    assert level.incoming_layouts==[committed]
    assert level.generate_brushes()==[]


def test_nonoverlapping_and_multiple_local_groups_extend_same_deck():
    level=Level("scene"); planner=DeckImportPlanner(level)
    first=rect("a",0,0,128,128); planner.commit(first,planner.analyze(first,DeckAssignmentMode.AUTO))
    for item in (rect("b",512,0,640,128),rect("c",0,512,128,640)):
        plan=planner.analyze(item,DeckAssignmentMode.AUTO)
        assert plan.proposed_target_deck=="deck_1" and plan.resolution_reason=="NON_CONFLICTING_SAME_DECK_EXTENSION"
        planner.commit(item,plan)
    assert len(level.decks)==1 and len(level.incoming_layouts)==3


def test_basic_xy_relationship_and_overlapping_new_deck_proposal():
    level=Level("scene"); planner=DeckImportPlanner(level)
    first=rect("a",clear_height=128,structural_thickness=16)
    planner.commit(first,planner.analyze(first,DeckAssignmentMode.AUTO))
    incoming=rect("overlap",32,32,96,96)
    plan=planner.analyze(incoming,DeckAssignmentMode.AUTO)
    assert plan.relevant_conflicting_regions==("a",)
    assert plan.vertical_placement_required and plan.vertical_placement_mode is VerticalPlacementMode.AUTO_ABOVE
    assert plan.proposed_target_deck=="deck_2" and plan.proposed_base_z==160
    assert plan.requires_user_review and plan.resolution_status is ImportResolutionStatus.RESOLVED


def test_deck_identity_is_independent_from_custom_base_z():
    level=Level("scene",decks=[DeckRegion("deck_7","Deck 7",-256)])
    plan=DeckImportPlanner(level).analyze(rect("custom",base_z=768),DeckAssignmentMode.EXPLICIT,"deck_7")
    assert plan.proposed_target_deck=="deck_7" and plan.proposed_base_z==768
    assert plan.vertical_placement_mode is VerticalPlacementMode.CUSTOM_Z


@pytest.mark.parametrize("value",[None,"","bad deck"])
def test_invalid_explicit_deck_reference_is_blocked(value):
    plan=DeckImportPlanner(Level("scene")).analyze(rect("bad"),DeckAssignmentMode.EXPLICIT,value)
    assert plan.resolution_status is ImportResolutionStatus.BLOCKED and not plan.can_commit
    with pytest.raises(ValueError,match="DECK_IMPORT_BLOCKED"):
        DeckImportPlanner(Level("other")).commit(rect("bad"),plan)


def test_normal_and_custom_deck_identifiers_have_no_ten_deck_limit():
    assert normal_deck_id(1)=="deck_1" and normal_deck_id(42)=="deck_42"
    with pytest.raises(ValueError): normal_deck_id(0)


def test_layout_hint_and_provenance_are_preserved():
    layout=rect("hinted",deck_hint="lab",provenance=DecisionProvenance.LAYER)
    plan=DeckImportPlanner(Level("scene",decks=[DeckRegion("main","Main")])).analyze(layout,DeckAssignmentMode.AUTO)
    assert plan.proposed_target_deck=="lab" and plan.decision_provenance is DecisionProvenance.LAYER


def test_structural_extent_distinguishes_clear_height_and_thickness():
    plan=DeckImportPlanner(Level("scene")).analyze(
        rect("extent",base_z=64,clear_height=192,structural_thickness=8),DeckAssignmentMode.AUTO)
    assert (plan.structural_bounds.min_z,plan.structural_bounds.max_z)==(56,264)
    assert plan.resolved_clear_height==192 and plan.resolved_thickness==8


def test_analysis_and_diagnostics_are_deterministic():
    planner=DeckImportPlanner(Level("scene")); layout=rect("same")
    assert planner.analyze(layout,DeckAssignmentMode.AUTO)==planner.analyze(layout,DeckAssignmentMode.AUTO)
