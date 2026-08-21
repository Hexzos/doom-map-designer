"""Generate the post-test M8.5.1 Deck import assignment checkpoint."""
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.deck_import import DeckAssignmentMode,DeckImportPlanner,IncomingLayout
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid

def region(x1,y1,x2,y2):
    return Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])

def encoded(value):
    if isinstance(value,Enum): return value.value
    raise TypeError(type(value).__name__)

def build_checkpoint():
    level=Level("m8_5_1"); planner=DeckImportPlanner(level); records=[]
    layouts=[
        IncomingLayout("case_a_first_layout",(region(0,0,256,192),),clear_height=128,structural_thickness=16,source="M8.5.1 CASE A"),
        IncomingLayout("case_b_local_extension",(region(384,0,608,160),),clear_height=160,structural_thickness=16,source="M8.5.1 CASE B"),
        IncomingLayout("case_c_xy_overlap",(region(64,32,224,160),),clear_height=144,structural_thickness=16,source="M8.5.1 CASE C"),
    ]
    for layout in layouts:
        plan=planner.analyze(layout,DeckAssignmentMode.AUTO); committed=planner.commit(layout,plan)
        layout_data={"id":layout.id,"regions":[{
            "points":[{"x":vertex.x,"y":vertex.y} for vertex in shape.vertices],
            "bounds":asdict(shape.bounds)} for shape in layout.regions],
            "deck_hint":layout.deck_hint,"base_z":layout.base_z,
            "clear_height":layout.clear_height,"structural_thickness":layout.structural_thickness,
            "provenance":layout.provenance,"source":layout.source}
        committed_data={"layout_id":layout.id,"deck_id":committed.deck_id,"base_z":committed.base_z,
                        "clear_height":committed.clear_height,"structural_thickness":committed.structural_thickness,
                        "structural_bounds":asdict(committed.structural_bounds)}
        records.append({"layout":layout_data,"plan":asdict(plan),"committed":committed_data})
        bounds=committed.structural_bounds
        for index,shape in enumerate(layout.regions):
            level.solids.append(Solid(f"{layout.id}_{index}",shape,bounds.min_z,bounds.max_z-bounds.min_z,
                                      "_emptyname",deck_id=committed.deck_id))
    shell=Room("sealed_deck_import_checkpoint",-192,-192,-64,1024,576,512,material="_emptyname")
    project=Project("DMD M8.5.1 Deck Import Assignment",levels=[level],rooms=[shell])
    report={"milestone":"M8.5.1","checkpoint_generated_after_automated_tests":True,
            "analysis_mutated_project":False,"commit_is_explicit":True,
            "layouts_and_plans":records,"committed_decks":[asdict(deck) for deck in level.decks]}
    return project,json.loads(json.dumps(report,default=encoded))

if __name__=="__main__":
    out=ROOT/"examples"/"generated"; mp=out/"dmd_m8_5_1_deck_import_assignment.map"; jp=out/"dmd_m8_5_1_deck_import_assignment.json"
    project,report=build_checkpoint(); Doom3MapExporter().export_project(project,mp)
    jp.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); print(mp); print(jp)
