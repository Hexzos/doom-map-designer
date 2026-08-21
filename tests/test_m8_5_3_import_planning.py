from pathlib import Path
import copy,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.deck_import import (DeckAssignmentMode,DeckImportPlanner,IncomingLayout,
    IncomingRegionProperties,VerticalPlacementMode)
from dmd.core.deck_region import DeckRegion
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level

def region(x1,y1,x2,y2): return Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])
def layout(identifier,shape=None,**kw): return IncomingLayout(identifier,(shape or region(0,0,128,128),),**kw)

def test_property_hierarchy_object_layout_deck_profile():
    level=Level("scene",decks=[DeckRegion("deck_1","Deck 1")])
    planner=DeckImportPlanner(level,deck_properties={"deck_1":IncomingRegionProperties(144,8)})
    object_value=IncomingLayout("object",(region(0,0,64,64),),clear_height=160,structural_thickness=16,
                                region_properties=(IncomingRegionProperties(192,32),))
    layout_value=layout("layout",clear_height=160,structural_thickness=16)
    deck_value=layout("deck")
    profile_value=DeckImportPlanner(Level("empty")).resolve_properties(layout("profile"),"deck_1")[0]
    assert planner.resolve_properties(object_value,"deck_1")[0].clear_height_source=="OBJECT"
    assert planner.resolve_properties(layout_value,"deck_1")[0].clear_height_source=="LAYOUT"
    assert planner.resolve_properties(deck_value,"deck_1")[0].clear_height_source=="DECK"
    assert profile_value.clear_height_source=="AUTHORING_PROFILE"

def test_local_region_heights_materialize_independently():
    level=Level("scene"); planner=DeckImportPlanner(level)
    incoming=IncomingLayout("mixed",(region(0,0,64,64),region(128,0,192,64)),
        region_properties=(IncomingRegionProperties(128,8),IncomingRegionProperties(256,16)))
    committed=planner.commit(incoming,planner.analyze(incoming,DeckAssignmentMode.AUTO))
    solids=planner.materialize(committed)
    assert [solid.height for solid in solids]==[144,288]
    assert [solid.z for solid in solids]==[-8,-16]

def test_end_to_end_analyze_plan_commit_then_existing_extrusion():
    level=Level("scene"); planner=DeckImportPlanner(level); incoming=layout("first")
    before=copy.deepcopy(level); plan=planner.analyze(incoming,DeckAssignmentMode.AUTO)
    assert level==before and plan.can_commit
    committed=planner.accept_safe(incoming,plan); solids=planner.materialize(committed)
    assert len(level.incoming_layouts)==1 and len(solids)==1
    assert len(solids[0].generate_brushes(level))==1

def test_plan_exposes_future_preview_information():
    planner=DeckImportPlanner(Level("scene")); first=layout("first")
    planner.commit(first,planner.analyze(first,DeckAssignmentMode.AUTO))
    plan=planner.analyze(layout("above",region(16,16,96,96)),DeckAssignmentMode.AUTO)
    assert plan.requested_deck is None and plan.proposed_target_deck=="deck_2"
    assert plan.xy_relationships and plan.relevant_conflicting_regions==("first",)
    assert plan.structural_bounds and plan.proposed_base_z is not None
    assert plan.diagnostics and plan.decision_provenance and plan.property_resolution

def test_integrated_two_local_groups_above_and_below():
    level=Level("scene"); planner=DeckImportPlanner(level)
    a=layout("deck1_a",region(0,0,128,128),clear_height=128)
    b=layout("deck1_b",region(384,0,512,128),clear_height=256)
    planner.commit(a,planner.analyze(a,DeckAssignmentMode.AUTO)); planner.commit(b,planner.analyze(b,DeckAssignmentMode.AUTO))
    above=layout("deck2",region(16,16,112,112),clear_height=144)
    above_record=planner.commit(above,planner.analyze(above,DeckAssignmentMode.AUTO))
    below=layout("deck3",region(400,16,496,112),clear_height=192)
    below_plan=planner.analyze(below,DeckAssignmentMode.AUTO,placement_mode=VerticalPlacementMode.AUTO_BELOW)
    below_record=planner.commit(below,below_plan)
    assert above_record.deck_id=="deck_2" and above_record.base_z==160
    assert below_record.deck_id=="deck_3" and below_record.base_z==-224
    assert len(level.decks)==3 and len(level.incoming_layouts)==4

def test_custom_deck_identity_and_negative_z_remain_independent():
    level=Level("scene",decks=[DeckRegion("deck_10","Deck 10",768)])
    planner=DeckImportPlanner(level); incoming=layout("custom",base_z=-256)
    plan=planner.analyze(incoming,DeckAssignmentMode.EXPLICIT,"deck_10")
    assert plan.proposed_target_deck=="deck_10" and plan.proposed_base_z==-256

def test_commit_and_materialization_are_separate_mutations():
    level=Level("scene"); planner=DeckImportPlanner(level); incoming=layout("first")
    record=planner.commit(incoming,planner.analyze(incoming,DeckAssignmentMode.AUTO))
    assert level.solids==[]
    level.solids.extend(planner.materialize(record))
    assert len(level.solids)==1

def test_integrated_pipeline_is_deterministic():
    def execute():
        level=Level("scene"); planner=DeckImportPlanner(level); results=[]
        for item in (layout("a"),layout("b",region(256,0,384,128)),layout("c",region(16,16,96,96))):
            plan=planner.analyze(item,DeckAssignmentMode.AUTO); results.append(plan); planner.commit(item,plan)
        committed=[(item.layout.id,item.deck_id,item.base_z,item.structural_bounds)
                   for item in level.incoming_layouts]
        return results,level.decks,committed
    assert execute()==execute()
