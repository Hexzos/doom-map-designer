"""Generate deterministic M8.6 connector candidate/placement debug data."""
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.connector_placement import *
from dmd.core.deck_import import DeckAssignmentMode,DeckImportPlanner,IncomingLayout
from dmd.core.deck_region import DeckRegion
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level

def shape(x1,y1,x2,y2): return Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])
def add(imports,identifier,deck,z,box):
    item=IncomingLayout(identifier,(shape(*box),),base_z=z,clear_height=128,structural_thickness=16)
    return imports.commit(item,imports.analyze(item,DeckAssignmentMode.EXPLICIT,deck))
def encoded(value):
    if isinstance(value,Enum): return value.value
    raise TypeError(type(value).__name__)
def plan_data(plan):
    data=asdict(plan); semantic=data.pop("resolved_connector",None)
    data["resolved_connector_type"]=type(plan.resolved_connector).__name__ if plan.resolved_connector else None
    return data

def build_report():
    level=Level("m8_6",decks=[DeckRegion("lower_semantic","Lower"),DeckRegion("upper_semantic","Upper")])
    imports=DeckImportPlanner(level)
    add(imports,"lower_a","lower_semantic",0,(0,0,256,256)); add(imports,"upper_a","upper_semantic",160,(0,0,256,256))
    add(imports,"lower_b","lower_semantic",0,(512,0,768,256)); add(imports,"upper_b","upper_semantic",160,(512,0,768,256))
    planner=ConnectorPlacementPlanner(level)
    def intent(identifier,kind,**kwargs): return ConnectorIntent(identifier,ConnectorIntentMode.EXPLICIT,kind,
        source_region="lower_a:0",target_region="upper_a:0",**kwargs)
    straight=intent("straight_valid",PlannedConnectorType.STAIRCASE,orientation=CardinalOrientation.POS_X,
        preferred_xy=(0,32),available_footprint=LayoutBounds2D(0,240,0,64))
    blocked=intent("straight_blocked",PlannedConnectorType.STAIRCASE,preferred_xy=(32,32),available_footprint=LayoutBounds2D(0,64,0,64))
    ambiguous=intent("straight_ambiguous",PlannedConnectorType.STAIRCASE,preferred_xy=(256,256),available_footprint=LayoutBounds2D(0,512,0,512))
    lift=intent("lift_shaft",PlannedConnectorType.LIFT_SHAFT,preferred_xy=(64,64),available_footprint=LayoutBounds2D(0,128,0,128))
    platform=intent("platform_space",PlannedConnectorType.MOVING_PLATFORM_SPACE,preferred_xy=(192,192),available_footprint=LayoutBounds2D(128,256,128,256))
    scenarios=[]
    for item in (straight,blocked,ambiguous,lift,platform):
        candidate=planner.discover(item)[0]; plan=planner.plan(item,candidate)
        scenarios.append({"scenario":item.id,"intent":asdict(item),"candidate":asdict(candidate),"plan":plan_data(plan)})
        if item is lift and plan.can_commit: planner.commit(plan)
    conflict=intent("reservation_conflict",PlannedConnectorType.MOVING_PLATFORM_SPACE,
        preferred_xy=(64,64),available_footprint=LayoutBounds2D(0,128,0,128))
    conflict_candidate=planner.discover(conflict)[0]
    scenarios.append({"scenario":conflict.id,"intent":asdict(conflict),"candidate":asdict(conflict_candidate),
                      "plan":plan_data(planner.plan(conflict,conflict_candidate))})
    auto=ConnectorIntent("auto_local_groups",ConnectorIntentMode.AUTO)
    return json.loads(json.dumps({"milestone":"M8.6","geometry_changed":False,"map_generated":False,
        "runtime_systems_generated":False,"auto_candidates":[asdict(item) for item in planner.discover(auto)],
        "scenarios":scenarios,"committed_reservations":[asdict(item) for item in level.connector_reservations]},default=encoded))

if __name__=="__main__":
    path=ROOT/"examples"/"generated"/"dmd_m8_6_connector_planning.json"
    path.write_text(json.dumps(build_report(),indent=2)+"\n",encoding="utf-8"); print(path)
