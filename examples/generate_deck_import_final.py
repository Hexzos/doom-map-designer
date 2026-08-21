"""Generate final post-validation M8.5 import-planning artifacts."""
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.deck_import import DeckAssignmentMode,DeckImportPlanner,IncomingLayout,IncomingRegionProperties,VerticalPlacementMode
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room

def region(x1,y1,x2,y2): return Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])
def enum_value(value):
    if isinstance(value,Enum): return value.value
    raise TypeError(type(value).__name__)
def layout_data(item):
    return {"id":item.id,"regions":[{"points":[{"x":v.x,"y":v.y} for v in r.vertices],"bounds":asdict(r.bounds)} for r in item.regions],
            "deck_hint":item.deck_hint,"vertical_placement_hint":item.vertical_placement_hint,
            "clear_height":item.clear_height,"structural_thickness":item.structural_thickness,
            "base_z":item.base_z,"provenance":item.provenance,"source":item.source,
            "region_properties":[asdict(v) if v else None for v in item.region_properties]}

def build_final():
    level=Level("m8_5_final"); planner=DeckImportPlanner(level); records=[]
    cases=[
        (IncomingLayout("deck1_local_a",(region(0,0,224,176),),clear_height=128,structural_thickness=16,source="LOCAL_A"),None),
        (IncomingLayout("deck1_local_b",(region(384,0,608,176),),clear_height=256,structural_thickness=16,source="LOCAL_B"),None),
        (IncomingLayout("deck2_auto_above_a",(region(32,32,192,144),),clear_height=144,structural_thickness=16,source="AUTO_ABOVE"),VerticalPlacementMode.AUTO_ABOVE),
        (IncomingLayout("deck3_auto_below_b",(region(416,32,576,144),),clear_height=192,structural_thickness=16,source="AUTO_BELOW"),VerticalPlacementMode.AUTO_BELOW),
    ]
    for item,placement in cases:
        plan=planner.analyze(item,DeckAssignmentMode.AUTO,placement_mode=placement)
        committed=planner.commit(item,plan); level.solids.extend(planner.materialize(committed))
        records.append({"incoming_layout":layout_data(item),"deck_import_plan":asdict(plan),
                        "committed":{"layout_id":item.id,"deck_id":committed.deck_id,"base_z":committed.base_z,
                                     "clear_height":committed.clear_height,"structural_thickness":committed.structural_thickness,
                                     "structural_bounds":asdict(committed.structural_bounds),
                                     "region_properties":[asdict(v) for v in committed.region_properties]}})
    shell=Room("sealed_m8_5_final",-192,-192,-320,1024,576,832,material="_emptyname")
    project=Project("DMD M8.5 Deck Import Final",levels=[level],rooms=[shell])
    report={"milestone":"M8.5","phase_status":{"M8.5.1":"PASS","M8.5.1_manual":"PASS","M8.5.2":"PASS","M8.5.3":"PASS"},
            "checkpoint_generated_after_full_suite":True,"property_hierarchy":["OBJECT","LAYOUT","DECK","AUTHORING_PROFILE"],
            "analysis_plan_commit_explicit":True,"layouts_and_plans":records,
            "committed_decks":[asdict(deck) for deck in level.decks],
            "deck_bounds":[{"deck_id":deck.id,"bounds":asdict(level.deck_bounds(deck.id))} for deck in level.decks],
            "svg_parser_implemented":False,"map_format_changed":False}
    return project,json.loads(json.dumps(report,default=enum_value))

if __name__=="__main__":
    out=ROOT/"examples"/"generated"; mp=out/"dmd_m8_5_deck_import_final.map"; jp=out/"dmd_m8_5_deck_import_final.json"
    project,report=build_final(); Doom3MapExporter().export_project(project,mp)
    jp.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); print(mp); print(jp)
