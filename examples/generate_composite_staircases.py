"""Generate M8.4.3 L/U composite stair demo and analytical report."""
from dataclasses import asdict
from pathlib import Path
import json, sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.composite_staircase import *
from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.vertical_connector import *
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room

def make(identifier,shape,turn,origin,total=12,first=6,width=64,rise=16,run=24,depth=64,gap=16,cross=False,down=False):
    ox,oy=origin; side=-1 if turn is StairTurn.LEFT else 1; p1=(ox+first*run,oy); n2=total-first
    if shape is CompositeStairShape.L_SHAPED: p2=(p1[0],p1[1]+side*depth); end=(p2[0],p2[1]+side*n2*run)
    else: p2=(p1[0],p1[1]+side*(width+gap)); end=(p2[0]-n2*run,p2[1])
    low=ConnectorAnchor(ox,oy,0,"main"); high=ConnectorAnchor(end[0],end[1],total*rise,"upper" if cross else "main")
    source,target=(high,low) if down else (low,high)
    vc=VerticalConnector(identifier,identifier,VerticalConnectorType.STAIRCASE,(ConnectorStop("source",source),ConnectorStop("target",target)))
    return CompositeStaircase(vc,shape,width,rise,run,depth,(1,0),turn,first,gap)

def build_demo():
    level=Level("m8_4_3",decks=[DeckRegion("main","Main"),DeckRegion("upper","Upper")],rooms=[Room("validation",-512,-512,0,256,256,160,deck_id="main")])
    stairs=[make("l_left",CompositeStairShape.L_SHAPED,StairTurn.LEFT,(512,0)),make("l_right",CompositeStairShape.L_SHAPED,StairTurn.RIGHT,(1024,0),cross=True),make("u_left",CompositeStairShape.U_SHAPED,StairTurn.LEFT,(1536,0),gap=24),make("l_down",CompositeStairShape.L_SHAPED,StairTurn.RIGHT,(2048,0),down=True)]
    report={"parameters_are_authoring_examples":True,"stairs":[]}
    for item in stairs:
        low,high,total,first,second,flights,landing,resolved=item._resolve()
        report["stairs"].append({"id":item.id,"shape":item.shape.value,"source":asdict(item.connector.source_anchor),"target":asdict(item.connector.target_anchor),"initial_heading":item.initial_heading,"turn":item.turn.value,"width":item.width,"rise":item.rise,"run":item.run,"total_steps":total,"flight_steps":[first,second],"landing_elevation":landing.elevation,"landing_depth":item.landing_depth,"flight_gap":item.flight_gap,"flight_brush_counts":[len(f.generate_brushes()) for f in flights],"landing_brush_count":1,"total_generated_brushes":len(item.generate_brushes()),"grid_16_compatible":item.aligned_to_16,"grid_8_compatible":item.aligned_to_8,"warnings":item.warnings,"resolved_endpoint":resolved,"endpoint_error":[resolved[0]-high.x,resolved[1]-high.y,high.z-high.z]})
    return Project("DMD M8.4.3 Composite Staircases",levels=[level],geometry_generators=stairs),report

if __name__=="__main__":
    out=ROOT/"examples"/"generated"; mp=out/"dmd_m8_4_3_composite_staircases.map"; jp=out/"dmd_m8_4_3_composite_staircases.json"; project,report=build_demo(); Doom3MapExporter().export_project(project,mp); jp.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); print(mp); print(jp)
