"""Generate the single final M8.4 floating-tread checkpoint and report."""
from dataclasses import asdict
from pathlib import Path
import json, sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from dmd.core.composite_staircase import CompositeStairShape,CompositeStaircase,StairTurn
from dmd.core.connector_validation import brush_bounds,connector_bounds
from dmd.core.deck_region import DeckRegion
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor,ConnectorStop,VerticalConnector,VerticalConnectorType
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid
MATERIAL="_emptyname"

def platform(name,x1,y1,x2,y2,top_z,deck):
    fp=Footprint2D(points=[Point2D(x1,y1),Point2D(x2,y1),Point2D(x2,y2),Point2D(x1,y2)])
    return Solid(name,fp,top_z-16,16,MATERIAL,deck_id=deck)

def connector(identifier,specs):
    stops=tuple(ConnectorStop(sid,ConnectorAnchor(x,y,z,deck,host),label)
                for sid,x,y,z,deck,host,label in specs)
    return VerticalConnector(identifier,identifier,VerticalConnectorType.STAIRCASE,stops)

def volume(b): return (b.max_x-b.min_x)*(b.max_y-b.min_y)*(b.max_z-b.min_z)

def stair_report(item,kind):
    if isinstance(item,StraightStaircase):
        tread_brushes=item.generate_brushes(); landing=None
        legacy=item.width*item.run*item.rise*sum(range(1,item.step_count+1))
    else:
        tread_brushes=[brush for flight in item.flights for brush in flight.generate_brushes()]
        landing=brush_bounds(item.landing.generate_brushes()[0])
        legacy=sum(item.width*item.run*item.rise*sum(range(1,f.step_count+1)) for f in item.flights)
        length=((item.landing.center_end[0]-item.landing.center_start[0])**2+
                (item.landing.center_end[1]-item.landing.center_start[1])**2)**.5
        legacy+=item.landing.width*length*item.landing.elevation
    treads=[brush_bounds(brush) for brush in tread_brushes]
    physical=sum(volume(b) for b in treads)+(volume(landing) if landing else 0)
    _,occupancy=connector_bounds(item)
    return {"id":item.id,"stair_type":kind,"construction":"FLOATING_TREADS",
            "source_elevation":item.connector.source_anchor.z,"target_elevation":item.connector.target_anchor.z,
            "rise":item.rise,"run":item.run,"width":item.width,"tread_thickness":item.tread_thickness,
            "step_count":item.step_count if isinstance(item,StraightStaircase) else item.total_step_count,
            "tread_bounds":[asdict(b) for b in treads],"landing_bounds":asdict(landing) if landing else None,
            "occupancy_bounds":asdict(occupancy),"generated_brush_count":len(item.generate_brushes()),
            "floating_physical_volume":physical,"estimated_previous_stacked_solid_volume":legacy,
            "redundant_volume_removed":legacy-physical}

def build_checkpoint():
    decks=[DeckRegion("lower","Lower",0),DeckRegion("middle","Middle",128),DeckRegion("upper","Upper",320)]
    solids=[platform("lower_surface",-128,-96,0,96,0,"lower"),
            platform("middle_surface",192,-96,352,96,128,"middle"),
            platform("upper_surface",496,208,672,336,320,"upper")]
    level=Level("m8_4_final",decks=decks,solids=solids)
    straight=StraightStaircase(connector("final_straight",(
        ("lower",0,0,0,"lower","lower_surface","Lower surface"),
        ("middle",192,0,128,"middle","middle_surface","Middle surface"))),64,16,24,MATERIAL,8)
    composite=CompositeStaircase(connector("final_composite_l",(
        ("middle",352,0,128,"middle","middle_surface","Middle surface"),
        ("upper",496,208,320,"upper","upper_surface","Upper surface"))),
        CompositeStairShape.L_SHAPED,64,16,24,64,(1,0),StairTurn.RIGHT,6,16,MATERIAL,8)
    shell=Room("sealed_floating_stair_checkpoint",-256,-256,-64,1152,768,512,material=MATERIAL)
    project=Project("DMD M8.4 Final Floating Stairs",levels=[level],rooms=[shell],geometry_generators=[straight,composite])
    report={"milestone":"M8.4 FINAL STAIR ADJUSTMENT","default_strategy":"FLOATING_TREADS",
            "walkable_top_convention":"source + rise through target","reserved_spaces_exported_as_solids":False,
            "stairs":[stair_report(straight,"STRAIGHT"),stair_report(composite,"L_SHAPED_COMPOSITE")]}
    return project,report

if __name__=="__main__":
    out=ROOT/"examples"/"generated"; mp=out/"dmd_m8_4_final_floating_stairs.map"; jp=out/"dmd_m8_4_final_floating_stairs.json"
    project,report=build_checkpoint(); Doom3MapExporter().export_project(project,mp)
    jp.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); print(mp); print(jp)
