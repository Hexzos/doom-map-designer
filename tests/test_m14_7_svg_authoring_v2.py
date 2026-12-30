from pathlib import Path
import copy

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import GeneratePhysicalGeometryCommand,MoveVectorObjectCommand,SetAuthoringLockCommand,SnapConnectionCommand,SvgAuthoringPropertyCommand
from dmd.persistence import deserialize_project,serialize_project
from dmd.project import (AUTHORING_MICRO_GAP_MM,NUMERIC_GEOMETRY_EPSILON,AssemblyPreviewService,
    BoundaryConnectionService,BoundaryConnectionState,CommitScope,DMDProject,PhysicalCommitService,
    SemanticObject,SvgProjectImportService,SvgUnitMapping,SvgUnitMode,physical_fingerprint)

ROOT=Path(__file__).resolve().parents[1];OUTLINE=ROOT/"tests/fixtures/legacy/svg/dmd_m14_7_outline_shared_boundaries.svg";NEAR=ROOT/"tests/fixtures/legacy/svg/dmd_m14_7_near_connection_3mm.svg";LEGACY=ROOT/"tests/fixtures/legacy/svg/dmd_m14_5_hollow_validation.svg"

def shape(object_id,kind,x0,y0,x1,y1):return SemanticObject(object_id,object_id,kind,"deck_default",footprint=((x0,y0),(x1,y0),(x1,y1),(x0,y1)),height=128,thickness=16,construction="HOLLOW",properties={"geometry_closed":True,"authoring_revision":1,"geometry_revision":1})
def imported(path=OUTLINE):
    p=DMDProject.new("M14.7");s=SvgProjectImportService().import_svg(p,path);objects={o.source_object_id:o for o in p.semantic_world.objects}
    for name,obj in objects.items():
        if obj.kind=="REFERENCE" and name in {"room_a","connector","room_b"}:
            for key,value in (("kind","CORRIDOR" if name=="connector" else "ROOM"),("height",128),("thickness",16),("construction","HOLLOW")):SvgAuthoringPropertyCommand(p,obj.id,key,value).redo()
    BoundaryConnectionService().refresh_project(p);return p,s,objects

def test_outline_fill_none_imports_closed_semantic_areas_and_preserves_source_style():
    project,_,objects=imported();assert set(objects)=={"room_a","corridor","room_b"};assert [o.kind for o in project.semantic_world.objects].count("ROOM")==2 and [o.kind for o in project.semantic_world.objects].count("CORRIDOR")==1
    assert all(o.properties["geometry_closed"] and o.properties["source_style"]["fill"] in {None,"none"} for o in objects.values())
    exact=[r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2" and r["relationship"]=="EXACT"];assert len(exact)==2 and all(r["opening_eligible"] and r["shared_width"]==160 for r in exact)

def test_stroke_width_is_visual_only_and_explicit_legacy_review_remains_supported(tmp_path):
    thin=OUTLINE.read_text(encoding="utf-8");wide=thin.replace('stroke-width="2"','stroke-width="16"');a=tmp_path/"a.svg";b=tmp_path/"b.svg";a.write_text(thin,encoding="utf-8");b.write_text(wide,encoding="utf-8");pa,sa,oa=imported(a);pb,sb,ob=imported(b)
    assert {k:v.footprint for k,v in oa.items()}=={k:v.footprint for k,v in ob.items()};qa=PhysicalCommitService().propose(pa,scope=CommitScope.ENTIRE_IMPORT,import_id=sa.id);qb=PhysicalCommitService().propose(pb,scope=CommitScope.ENTIRE_IMPORT,import_id=sb.id);brushes=lambda q:{u.physical_object.name:u.physical_object.brushes for u in q.units};assert qa.proposed_brush_count==qb.proposed_brush_count and brushes(qa)==brushes(qb)
    legacy,_,legacy_objects=imported(LEGACY);assert len(legacy_objects)==3 and {o.kind for o in legacy.semantic_world.objects}=={"ROOM","CORRIDOR"}

@pytest.mark.parametrize("gap,state",[(0,BoundaryConnectionState.EXACT),(.001,BoundaryConnectionState.NEAR),(1,BoundaryConnectionState.NEAR),(4.999,BoundaryConnectionState.NEAR),(5,BoundaryConnectionState.NEAR),(5.001,BoundaryConnectionState.DISCONNECTED),(8,BoundaryConnectionState.DISCONNECTED),(16,BoundaryConnectionState.DISCONNECTED)])
def test_physical_micro_gap_matrix(gap,state):
    service=BoundaryConnectionService();room=shape("room","ROOM",0,0,320,240);corridor=shape("corridor","CORRIDOR",80,240+gap,240,600+gap);result=service.analyze_pair(room,corridor,SvgUnitMapping(SvgUnitMode.MILLIMETERS,1,"TEST"));assert result.state is state
    assert result.opening_eligible is (state is BoundaryConnectionState.EXACT)

def test_unknown_scale_is_not_guessed_and_epsilon_is_separate():
    assert NUMERIC_GEOMETRY_EPSILON<AUTHORING_MICRO_GAP_MM/1000
    result=BoundaryConnectionService().analyze_pair(shape("r","ROOM",0,0,320,240),shape("c","CORRIDOR",80,243,240,600),SvgUnitMapping(SvgUnitMode.UNKNOWN));assert result.state is BoundaryConnectionState.DISCONNECTED and result.diagnostic=="PHYSICAL_SCALE_REQUIRED" and result.gap_mm is None

def test_point_touch_is_not_traversable_and_multiple_intervals_stay_distinct():
    service=BoundaryConnectionService();room=shape("r","ROOM",0,0,400,240);point=shape("p","CORRIDOR",400,240,500,400);assert service.analyze_pair(room,point,SvgUnitMapping(SvgUnitMode.MILLIMETERS,1)).state is BoundaryConnectionState.POINT_TOUCH
    first=shape("a","CORRIDOR",32,240,96,500);second=shape("b","CORRIDOR",256,240,320,500);values=[service.analyze_pair(room,item,SvgUnitMapping(SvgUnitMode.MILLIMETERS,1)) for item in (first,second)];assert len(values)==2 and all(v.opening_eligible and v.shared_width==64 for v in values)

def test_diagonal_parallel_gap_uses_real_geometric_distance():
    room=SemanticObject("r","r","ROOM","deck_default",footprint=((0,0),(100,100),(80,120),(-20,20)),height=128,thickness=16);offset=4/(2**.5);corridor=SemanticObject("c","c","CORRIDOR","deck_default",footprint=((20+offset,20-offset),(80+offset,80-offset),(70+offset,90-offset),(10+offset,30-offset)),height=128,thickness=16)
    result=BoundaryConnectionService().analyze_pair(room,corridor,SvgUnitMapping(SvgUnitMode.MILLIMETERS,1));assert result.state is BoundaryConnectionState.NEAR and result.gap_mm==pytest.approx(4)

def test_snap_is_explicit_undoable_creates_exact_relationship_and_does_not_commit_physical():
    project,session,objects=imported(NEAR);corridor=objects["corridor"];room=objects["room_a"];before=copy.deepcopy(project.physical_world);relation=next(r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2");assert relation["relationship"]=="NEAR" and not relation["opening_eligible"] and relation["gap_mm"]==pytest.approx(3);(a,b)=relation["marker_segment"];assert ((a[0]-b[0])**2+(a[1]-b[1])**2)**.5==pytest.approx(3)
    revision=corridor.properties["authoring_revision"];stack=QUndoStack();stack.push(SnapConnectionCommand(project,corridor.id,room.id));exact=next(r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2");assert exact["relationship"]=="EXACT" and exact["opening_eligible"] and corridor.properties["authoring_revision"]==revision+1 and project.physical_world==before
    stack.undo();assert next(r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2")["relationship"]=="NEAR";stack.redo();assert next(r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2")["relationship"]=="EXACT"
    proposal=PhysicalCommitService().propose(project,scope=CommitScope.ENTIRE_IMPORT,import_id=session.id);assert proposal.can_commit and len(proposal.opening_records)==1

def test_outline_hollow_commit_preview_persistence_and_selective_preservation():
    project,session,objects=imported();snapshot=copy.deepcopy(project.physical_world);scene=AssemblyPreviewService().build(project);assert scene.ready_count==3 and project.physical_world==snapshot
    service=PhysicalCommitService();proposal=service.propose(project,scope=CommitScope.ENTIRE_IMPORT,import_id=session.id);assert proposal.can_commit and len(proposal.opening_records)==2;service.commit(project,proposal);assert len(project.physical_world.objects)==3 and len(project.physical_world.openings)==2
    loaded=deserialize_project(serialize_project(project));assert serialize_project(loaded)==serialize_project(project);room_a=objects["room_a"];fingerprint=physical_fingerprint(next(o for o in project.physical_world.objects if o.semantic_object_id==room_a.id));assert physical_fingerprint(next(o for o in loaded.physical_world.objects if o.semantic_object_id==room_a.id))==fingerprint

def test_connection_edit_reanalysis_selective_rebuild_and_location_membership_preserve_unrelated():
    project,session,objects=imported();service=PhysicalCommitService();service.commit(project,service.propose(project,scope=CommitScope.ENTIRE_IMPORT,import_id=session.id));room_a=objects["room_a"];room_b=objects["room_b"];corridor=objects["corridor"];before=physical_fingerprint(next(o for o in project.physical_world.objects if o.semantic_object_id==room_a.id));members=sorted((room_b.id,corridor.id));project.extensions["org.doom-map-designer.locations-v1"]={"locations":[{"id":"location:test","internal_name":"maintenance","display_name":"Maintenance","member_object_ids":members}]}
    stack=QUndoStack();stack.push(SetAuthoringLockCommand(project,(room_b.id,),False));stack.push(MoveVectorObjectCommand(project,room_b.id,0,3));relations=[r for r in project.semantic_world.relationships if r.get("contract")=="SVG_AUTHORING_V2" and room_b.id in {r.get("source_id"),r.get("target_id")}];assert len(relations)==1 and relations[0]["relationship"]=="NEAR"
    proposal=service.propose(project,(room_b.id,),CommitScope.AFFECTED);assert set(proposal.affected_ids)=={room_b.id,corridor.id};service.commit(project,proposal);assert physical_fingerprint(next(o for o in project.physical_world.objects if o.semantic_object_id==room_a.id))==before and project.extensions["org.doom-map-designer.locations-v1"]["locations"][0]["member_object_ids"]==members
