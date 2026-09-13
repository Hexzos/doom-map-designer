import copy
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QUndoStack

from dmd.core.deck import Deck
from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.commands import (CSGSubtractCommand,CreateBrushCommand,CreateTechnicalEntityCommand,
    DeletePhysicalBrushCommand,ExtrudeFaceCommand,SplitBrushCommand)
from dmd.gui.viewports.physical2d import _resize_rect
from dmd.project import (AuthoringStatus,BrushAuthoringService,DMDProject,PhysicalCSGService,
    PhysicalCommitService,PhysicalObject,PhysicalSafetyStatus,PlaneSolidService,SemanticObject,
    TechnicalEntityService,VisportalValidator,dmd_created_properties)

def project():return DMDProject.new("M14.16")
def add_manual(value,bounds,name="Brush"):
    obj=PhysicalObject(f"physical:{name}",name,"BRUSH_GROUP",(create_box_brush(*bounds,"textures/common/caulk"),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":[f"brush:{name}"]});value.physical_world.objects.append(obj);return obj
def committed_room():
    value=project();value.add_deck(Deck("deck_1","Deck 1",1,0));value.extensions["semantic_spatial_resolved_runtime"]=True;props=dmd_created_properties();props.update({"semantic_resolved":True,"geometry_closed":True,"extrusion_configured":True,"material":"textures/common/caulk"});obj=SemanticObject("semantic:room","Room","ROOM","deck_1",footprint=((0,0),(320,0),(320,256),(0,256)),base_z=0,height=192,thickness=16,construction="HOLLOW",properties=props);value.semantic_world.objects.append(obj);service=PhysicalCommitService();proposal=service.propose(value,(obj.id,));service.commit(value,proposal);return value,obj

def test_drag_create_snaps_z_warns_tiny_and_zero_drag_is_empty():
    service=BrushAuthoringService();proposal=service.create((3,7),(131,67),32,128,16);assert proposal.can_commit and proposal.metadata["bounds"]==(0,0,32,128,64,160)
    assert service.create((0,0),(8,8),0,4,8).status is AuthoringStatus.WARNING and service.create((4,4),(4,4),0,128,16).status is AuthoringStatus.EMPTY

def test_create_command_is_one_undo_redo_transaction():
    value=project();stack=QUndoStack();stack.push(CreateBrushCommand(value,(0,0),(64,96),0,128,16));assert len(value.physical_world.objects)==1
    stack.undo();assert not value.physical_world.objects
    stack.redo();assert value.physical_world.objects[0].properties["physical_override_state"]=="MANUALLY_ADDED"

def test_subtract_decomposes_into_valid_nonoverlapping_box_candidates():
    result=PhysicalCSGService().subtract(create_box_brush(0,0,0,128,128,128),create_box_brush(32,32,32,96,96,96));assert result.can_commit and len(result.brushes)==6 and result.metadata["removed_volume"]==64**3
    assert all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in result.brushes)

def test_intersection_empty_and_exact_positive():
    service=PhysicalCSGService();a=create_box_brush(0,0,0,64,64,64);b=create_box_brush(32,32,32,96,96,96);assert service.intersect(a,b).can_commit
    assert service.intersect(a,create_box_brush(80,80,80,96,96,96)).status is AuthoringStatus.EMPTY

def test_merge_accepts_convex_union_and_rejects_concave_bbox_fill():
    service=PhysicalCSGService();a=create_box_brush(0,0,0,64,64,64);assert service.merge(a,create_box_brush(64,0,0,128,64,64)).can_commit
    assert service.merge(a,create_box_brush(64,64,0,128,128,64)).status is AuthoringStatus.REJECTED

def test_shell_has_six_safe_pieces_and_rejects_collapsed_interior():
    service=PhysicalCSGService();solid=create_box_brush(0,0,0,128,160,192);shell=service.shell(solid,16);assert len(shell.brushes)==6 and all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in shell.brushes)
    assert service.shell(solid,64).status is AuthoringStatus.REJECTED

def test_split_clip_and_new_face_extrusion_preserve_exact_boundaries():
    service=PhysicalCSGService();solid=create_box_brush(0,0,0,128,128,128);split=service.split(solid,"x",64);assert len(split.brushes)==2
    assert service.clip(solid,"x",64,"HIGH").can_commit
    extrusion=service.extrude_face(solid,3,32);old=PlaneSolidService().analyze(solid).metrics.bounds;new=PlaneSolidService().analyze(extrusion.brushes[0]).metrics.bounds;assert set(old)&set(new) and extrusion.metadata["shared_boundary"]=="EXACT"

def test_complex_csg_command_undo_restores_both_sources():
    value=project();add_manual(value,(0,0,0,128,128,128),"target");add_manual(value,(32,32,32,96,96,96),"cutter");stack=QUndoStack();stack.push(CSGSubtractCommand(value,"brush:target","brush:cutter"));assert len(value.physical_world.objects)==1 and len(value.physical_world.objects[0].brushes)==6
    stack.undo();assert len(value.physical_world.objects)==2
    stack.redo();assert len(value.physical_world.objects[0].brushes)==6

def test_split_and_face_extrude_commands_are_undoable():
    value=project();add_manual(value,(0,0,0,128,128,128));stack=QUndoStack();stack.push(SplitBrushCommand(value,"brush:Brush","z",64));assert len(value.physical_world.objects[0].brushes)==2;stack.undo();assert len(value.physical_world.objects[0].brushes)==1
    stack.push(ExtrudeFaceCommand(value,"brush:Brush",3,32));assert len(value.physical_world.objects)==2;stack.undo();assert len(value.physical_world.objects)==1

def test_point_and_projected_lights_have_unique_names_and_export(tmp_path):
    value,_=committed_room();service=TechnicalEntityService();point=service.point_light(value,(64,64,96),(200,160,120));service.all(value).append(point);projected=service.projected_light(value,(128,128,160));stack=QUndoStack();stack.push(CreateTechnicalEntityCommand(value,projected,text="Create Projected Light"));assert point["name"]=="light_001" and projected["name"]=="light_002"
    content=Doom3MapExporter().export_project(value.as_map_project(),tmp_path/"lights.map",include_light=False).read_text();assert '"light_radius" "200 160 120"' in content and '"light_target" "0 0 -256"' in content
    stack.undo();assert len(service.all(value))==1;stack.redo();assert len(service.all(value))==2

def test_visportal_manual_opening_assist_and_invalid_diagnostics():
    service=VisportalValidator();bounds=(128,0,0,136,96,128);manual=service.create(bounds,8);assert manual.can_commit and manual.brushes[0].material==service.MATERIAL
    opening={"id":"opening:1","bounds":bounds};assert service.create(bounds,8,opening).metadata["opening_id"]=="opening:1"
    invalid=service.create((0,0,0,0,64,64),8);assert invalid.status is AuthoringStatus.REJECTED and {item.code for item in invalid.diagnostics}>={"VISPORTAL_ZERO_AREA"}

def test_generated_delete_tracks_override_and_blocks_silent_regeneration():
    value,obj=committed_room();physical=value.physical_world.objects[0];physical.properties["internal_edit_locked"]=False;brush_id=physical.properties["brush_ids"][0];source=copy.deepcopy(obj.footprint);command=DeletePhysicalBrushCommand(value,brush_id);command.redo();assert obj.footprint==source and value.physical_world.objects[0].properties["physical_manual_divergence"]
    assert not PhysicalCommitService().propose(value,(obj.id,)).can_commit

def test_deleting_last_generated_brush_persists_tombstone_override():
    value,obj=committed_room();physical=value.physical_world.objects[0];physical.brushes=(physical.brushes[0],);physical.properties.update({"brush_ids":["brush:last"],"internal_edit_locked":False});command=DeletePhysicalBrushCommand(value,"brush:last");command.redo();assert value.physical_world.extensions["org.doom-map-designer.physical-overrides-v1"][0]["state"]=="MANUALLY_DELETED"
    assert not PhysicalCommitService().propose(value,(obj.id,)).can_commit;command.undo();assert not value.physical_world.extensions["org.doom-map-designer.physical-overrides-v1"]

def test_resize_handles_support_free_proportional_and_centered_scaling():
    old=QRectF(0,0,100,50);free,pivot=_resize_rect(old,"se",QPointF(150,100));assert (free.width(),free.height())==(150,100) and pivot==old.topLeft()
    proportional,pivot=_resize_rect(old,"se",QPointF(150,100),Qt.KeyboardModifier.ShiftModifier);assert (proportional.width(),proportional.height())==(200,100) and proportional.topLeft()==old.topLeft()
    side,pivot=_resize_rect(old,"e",QPointF(150,25));assert (side.width(),side.height())==(150,50) and pivot==QPointF(0,25)
    side_proportional,_=_resize_rect(old,"e",QPointF(150,25),Qt.KeyboardModifier.ShiftModifier);assert (side_proportional.width(),side_proportional.height())==(150,75)
    centered,pivot=_resize_rect(old,"e",QPointF(150,25),Qt.KeyboardModifier.AltModifier);assert (centered.left(),centered.right())==(-50,150) and pivot==old.center()
