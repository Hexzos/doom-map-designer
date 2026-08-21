from pathlib import Path
import copy,sys
import pytest
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.connector_placement import *
from dmd.core.deck_import import DeckAssignmentMode,DeckImportPlanner,IncomingLayout
from dmd.core.deck_region import DeckRegion
from dmd.core.deck_spatial import XYRelation
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level
from dmd.core.lift import LiftConnector
from dmd.core.moving_platform import MovingPlatformConnector
from dmd.core.straight_staircase import StraightStaircase

def shape(x1,y1,x2,y2): return Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])
def add(planner,identifier,deck,z,box=(0,0,256,256),height=128):
    item=IncomingLayout(identifier,(shape(*box),),base_z=z,clear_height=height,structural_thickness=16)
    plan=planner.analyze(item,DeckAssignmentMode.EXPLICIT,deck); return planner.commit(item,plan)
def scene(overlap=True):
    level=Level("scene",decks=[DeckRegion("upper_name","Upper Name"),DeckRegion("lower_name","Lower Name")])
    planner=DeckImportPlanner(level); add(planner,"low","lower_name",0)
    add(planner,"high","upper_name",160,(0,0,256,256) if overlap else (1024,0,1280,256))
    return level
def explicit(kind=PlannedConnectorType.STAIRCASE,**kw):
    return ConnectorIntent("intent",ConnectorIntentMode.EXPLICIT,kind,
                           source_region="low:0",target_region="high:0",**kw)

def test_auto_candidate_local_direction_and_deck_id_not_z():
    level=scene(); candidates=ConnectorPlacementPlanner(level).discover(ConnectorIntent("auto",ConnectorIntentMode.AUTO))
    assert len(candidates)==1; item=candidates[0]
    assert item.source_deck=="lower_name" and item.target_deck=="upper_name" and item.delta_z==160
    assert item.narrow_phase_overlap and item.xy_relationship is XYRelation.IDENTICAL_OR_NEAR_IDENTICAL

def test_explicit_direction_is_preserved_even_downward():
    level=scene(); intent=ConnectorIntent("down",ConnectorIntentMode.EXPLICIT,PlannedConnectorType.STAIRCASE,
        source_region="high:0",target_region="low:0")
    item=ConnectorPlacementPlanner(level).discover(intent)[0]
    assert item.source_region=="high:0" and item.delta_z==-160

def test_same_deck_vertical_candidate_is_allowed():
    level=Level("same",decks=[DeckRegion("main","Main")]); imports=DeckImportPlanner(level)
    add(imports,"low","main",0); add(imports,"high","main",192)
    candidates=ConnectorPlacementPlanner(level).discover(ConnectorIntent("auto",ConnectorIntentMode.AUTO))
    assert len(candidates)==1 and candidates[0].source_deck==candidates[0].target_deck

def test_far_nonrelated_regions_produce_no_auto_candidate():
    assert ConnectorPlacementPlanner(scene(False)).discover(ConnectorIntent("auto",ConnectorIntentMode.AUTO))==()

def test_multiple_local_groups_remain_independent_and_deterministic():
    level=scene(); imports=DeckImportPlanner(level)
    add(imports,"low_b","lower_name",0,(512,0,768,256)); add(imports,"high_b","upper_name",160,(512,0,768,256))
    planner=ConnectorPlacementPlanner(level); intent=ConnectorIntent("auto",ConnectorIntentMode.AUTO)
    first=planner.discover(intent); second=planner.discover(intent)
    assert first==second and [c.candidate_id for c in first]==sorted(c.candidate_id for c in first)
    assert any(c.source_region=="low:0" and c.target_region=="high:0" for c in first)
    assert any(c.source_region=="low_b:0" and c.target_region=="high_b:0" for c in first)

def test_adjacent_regions_support_stair_candidate_only():
    level=Level("adjacent",decks=[DeckRegion("a","A"),DeckRegion("b","B")]); imports=DeckImportPlanner(level)
    add(imports,"low","a",0,(0,0,128,128)); add(imports,"high","b",128,(128,0,256,128))
    item=ConnectorPlacementPlanner(level).discover(ConnectorIntent("auto",ConnectorIntentMode.AUTO))[0]
    assert item.xy_relationship is XYRelation.TOUCHING
    assert item.potential_connector_types==(PlannedConnectorType.STAIRCASE,)

@pytest.mark.parametrize("orientation,point,bounds",[
    (CardinalOrientation.POS_X,(0,32),LayoutBounds2D(0,240,0,64)),
    (CardinalOrientation.NEG_X,(240,32),LayoutBounds2D(0,240,0,64)),
    (CardinalOrientation.POS_Y,(32,0),LayoutBounds2D(0,64,0,240)),
    (CardinalOrientation.NEG_Y,(32,240),LayoutBounds2D(0,64,0,240)),])
def test_explicit_stair_orientations_fit(orientation,point,bounds):
    planner=ConnectorPlacementPlanner(scene()); intent=explicit(orientation=orientation,preferred_xy=point,available_footprint=bounds)
    plan=planner.plan(intent,planner.discover(intent)[0])
    assert plan.status is PlacementStatus.VALID and plan.orientation is orientation
    assert isinstance(plan.resolved_connector,StraightStaircase)

def test_stair_run_and_width_insufficient_block():
    planner=ConnectorPlacementPlanner(scene()); intent=explicit(preferred_xy=(32,32),available_footprint=LayoutBounds2D(0,64,0,64))
    plan=planner.plan(intent,planner.discover(intent)[0])
    assert plan.status is PlacementStatus.BLOCKED and not plan.viable_orientations

def test_single_auto_orientation_resolves_and_multiple_are_ambiguous():
    planner=ConnectorPlacementPlanner(scene()); candidate=planner.discover(explicit())[0]
    single=ConnectorIntent("single",ConnectorIntentMode.EXPLICIT,PlannedConnectorType.STAIRCASE,
        source_region="low:0",target_region="high:0",preferred_xy=(0,32),available_footprint=LayoutBounds2D(0,240,0,64))
    ambiguous=ConnectorIntent("many",ConnectorIntentMode.EXPLICIT,PlannedConnectorType.STAIRCASE,
        source_region="low:0",target_region="high:0",preferred_xy=(256,256),available_footprint=LayoutBounds2D(0,512,0,512))
    assert planner.plan(single,candidate).status is PlacementStatus.VALID
    assert planner.plan(ambiguous,candidate).status is PlacementStatus.AMBIGUOUS

def test_rise_that_does_not_reach_target_blocks():
    planner=ConnectorPlacementPlanner(scene()); intent=explicit(dimensions=ConnectorDimensions(rise=15),
        preferred_xy=(0,32),available_footprint=LayoutBounds2D(0,256,0,64))
    assert planner.plan(intent,planner.discover(intent)[0]).status is PlacementStatus.BLOCKED

def test_valid_lift_shaft_and_insufficient_footprint():
    planner=ConnectorPlacementPlanner(scene())
    valid=explicit(PlannedConnectorType.LIFT_SHAFT,available_footprint=LayoutBounds2D(0,128,0,128),preferred_xy=(64,64))
    small=explicit(PlannedConnectorType.LIFT_SHAFT,available_footprint=LayoutBounds2D(0,64,0,64),preferred_xy=(32,32))
    candidate=planner.discover(valid)[0]
    good=planner.plan(valid,candidate); bad=planner.plan(small,candidate)
    assert good.status is PlacementStatus.VALID and isinstance(good.resolved_connector,LiftConnector)
    assert bad.status is PlacementStatus.BLOCKED

def test_lift_structural_conflict_and_multilevel_span_metadata():
    planner=ConnectorPlacementPlanner(scene()); intent=explicit(PlannedConnectorType.LIFT_SHAFT,
        available_footprint=LayoutBounds2D(0,128,0,128),preferred_xy=(64,64))
    candidate=planner.discover(intent)[0]
    obstacle=StructuralObstacle("wall",StructuralBounds(32,96,32,96,32,96))
    plan=planner.plan(intent,candidate,obstacles=(obstacle,))
    assert plan.status is PlacementStatus.BLOCKED and plan.structural_conflicts==("wall",)
    assert candidate.delta_z==160 and plan.reservation.max_z-plan.reservation.min_z>=160

def test_valid_moving_platform_space_keeps_geometry_and_travel_distinct():
    planner=ConnectorPlacementPlanner(scene()); intent=explicit(PlannedConnectorType.MOVING_PLATFORM_SPACE,
        available_footprint=LayoutBounds2D(0,128,0,128),preferred_xy=(64,64))
    plan=planner.plan(intent,planner.discover(intent)[0])
    assert plan.status is PlacementStatus.VALID and isinstance(plan.resolved_connector,MovingPlatformConnector)
    assert plan.reservation.max_z-plan.reservation.min_z > plan.resolved_connector.platform.thickness

def test_platform_travel_conflict_blocks():
    planner=ConnectorPlacementPlanner(scene()); intent=explicit(PlannedConnectorType.MOVING_PLATFORM_SPACE,
        available_footprint=LayoutBounds2D(0,128,0,128),preferred_xy=(64,64))
    obstacle=StructuralObstacle("beam",StructuralBounds(48,80,48,80,32,96))
    assert planner.plan(intent,planner.discover(intent)[0],obstacles=(obstacle,)).status is PlacementStatus.BLOCKED

def test_reservation_conflict_commit_and_no_csg_or_geometry_mutation():
    level=scene(); planner=ConnectorPlacementPlanner(level)
    lift=explicit(PlannedConnectorType.LIFT_SHAFT,available_footprint=LayoutBounds2D(0,128,0,128),preferred_xy=(64,64))
    candidate=planner.discover(lift)[0]; committed=planner.commit(planner.plan(lift,candidate))
    before_brushes=level.generate_brushes()
    platform=ConnectorIntent("platform",ConnectorIntentMode.EXPLICIT,PlannedConnectorType.MOVING_PLATFORM_SPACE,
        source_region="low:0",target_region="high:0",available_footprint=LayoutBounds2D(0,128,0,128),preferred_xy=(64,64))
    blocked=planner.plan(platform,candidate)
    assert committed.reservation.status=="COMMITTED" and blocked.status is PlacementStatus.BLOCKED
    assert blocked.reservation_conflicts==(committed.reservation.reservation_id,)
    assert level.generate_brushes()==before_brushes==[]

def test_planning_does_not_mutate_and_blocked_commit_protected():
    level=scene(); planner=ConnectorPlacementPlanner(level)
    before=(tuple(level.decks),tuple((item.layout.id,item.deck_id,item.base_z) for item in level.incoming_layouts),
            tuple(level.connector_records),tuple(level.connector_reservations),len(level.generate_brushes()))
    intent=explicit(preferred_xy=(32,32),available_footprint=LayoutBounds2D(0,64,0,64))
    plan=planner.plan(intent,planner.discover(intent)[0])
    after=(tuple(level.decks),tuple((item.layout.id,item.deck_id,item.base_z) for item in level.incoming_layouts),
           tuple(level.connector_records),tuple(level.connector_reservations),len(level.generate_brushes()))
    assert after==before
    with pytest.raises(ValueError,match="CONNECTOR_BLOCKED"): planner.commit(plan)

def test_stair_commit_reuses_floating_tread_generator_without_auto_export():
    level=scene(); planner=ConnectorPlacementPlanner(level)
    intent=explicit(orientation=CardinalOrientation.POS_X,preferred_xy=(0,32),available_footprint=LayoutBounds2D(0,240,0,64))
    record=planner.commit(planner.plan(intent,planner.discover(intent)[0]))
    stair=record.semantic_connector; brushes=stair.generate_brushes()
    from dmd.core.connector_validation import brush_bounds
    assert isinstance(stair,StraightStaircase)
    assert all(brush_bounds(b).max_z-brush_bounds(b).min_z==8 for b in brushes)
    assert level.generate_brushes()==[]
