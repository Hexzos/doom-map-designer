"""Generate the canonical M15.4-R2 Gate E persistence and engine fixture."""
from __future__ import annotations
from hashlib import sha256
from json import dumps
from pathlib import Path

from dmd.core.deck import Deck
from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.commands import CreateVisportalTechnicalCommand
from dmd.persistence.dmd_v1 import DmdProjectStore
from dmd.project import BrushAuthoringService,DMDProject,PhysicalObject,PhysicalSafetyStatus,PlaneSolidService,SemanticObject,TechnicalEntityService,VisportalValidator

ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"build"/"test-artifacts"/"m15"/"m15_4_gate_e"

def build():
    project=DMDProject.new("M15.4 Gate E Technical Entity Authoring");project.add_deck(Deck("deck","Ground",1,0));project.semantic_world.objects.append(SemanticObject("semantic:room","Gate E Room","ROOM","deck",footprint=((0,0),(256,0),(256,256),(0,256)),base_z=0,height=128,thickness=16,construction="HOLLOW",properties={"geometry_closed":True,"semantic_resolved":True,"deck_resolved":True}))
    material="textures/common/caulk";shell=(create_box_brush(-16,-16,-16,272,272,0,material),create_box_brush(-16,-16,128,272,272,144,material),create_box_brush(-16,0,0,0,256,128,material),create_box_brush(256,0,0,272,256,128,material),create_box_brush(0,-16,0,256,0,128,material),create_box_brush(0,256,0,256,272,128,material));project.physical_world.objects.append(PhysicalObject("physical:shell","Sealed Room","BRUSH_GROUP",shell,semantic_object_id="semantic:room",properties={"provenance":"MANUAL_PHYSICAL","brush_ids":[f"brush:shell:{i}" for i in range(6)]}))
    service=TechnicalEntityService();values=service.all(project);values.extend((service.player_spawn(project,(128,128,32),90,"gate_e_player"),service.point_light(project,(96,128,96),(220,180,160),(.8,.9,1),"gate_e_point"),service.projected_light(project,(200,128,96),(-96,0,-64),(0,64,0),(0,0,56),(0,0,0),(-96,0,-64),"gate_e_projected")))
    bounds=(120,0,0,136,.25,96);proposal=VisportalValidator().create(bounds,.25);physical=BrushAuthoringService().physical_object(proposal,"Gate E Visportal",provenance="TECHNICAL_VISPORTAL");portal=service.visportal(project,bounds,physical.id,"gate_e_visportal");physical.properties.update({"technical_owner_id":portal["id"],"technical_role":"VISPORTAL_SURFACE"});CreateVisportalTechnicalCommand(project,portal,physical).redo();return project

def main():
    OUT.mkdir(parents=True,exist_ok=True);project=build();reports=[PlaneSolidService().analyze(brush) for obj in project.physical_world.objects for brush in obj.brushes];assert all(report.status is PhysicalSafetyStatus.SAFE for report in reports);dmd=OUT/"dmd_m15_4_gate_e_technical_entities.dmd";mp=OUT/"dmd_m15_4_gate_e_technical_entities.map";DmdProjectStore().save_as(project,dmd);Doom3MapExporter().export_project(project.as_map_project(),mp,include_player_start=True,include_light=False);text=mp.read_text(encoding="utf-8");receipt={"milestone":"M15.4-R2_GATE_E","dmd":dmd.name,"map":mp.name,"brushes":len(reports),"brush_safety":"PASS","player_spawn":text.count('"classname" "info_player_start"'),"point_light":'"light_radius" "220 180 160"' in text,"projected_light":'"light_target" "-96 0 -64"' in text,"visportal_material":"textures/editor/visportal" in text,"helper_brushes_exported":False,"sha256":sha256(mp.read_bytes()).hexdigest(),"dmap":"PENDING"};(OUT/"validation_receipt.json").write_text(dumps(receipt,indent=2)+"\n",encoding="utf-8");print(mp)

if __name__=="__main__":main()
