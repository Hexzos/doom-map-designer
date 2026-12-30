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

def test_visportal_structural_fit_minimal_overlap_and_four_edge_seal():
    from dmd.project import PortalSealValidator,SemanticObject
    value=project();value.semantic_world.objects.extend((SemanticObject("room","Room","ROOM",None),SemanticObject("corridor","Corridor","CORRIDOR",None)))
    # Opening lies on X=64. Structural frame covers left/right/top/bottom;
    # technical/decorative geometry is deliberately not needed for the seal.
    boxes=((60,0,0,68,30,100),(60,70,0,68,100,100),(60,30,0,68,70,20),(60,30,80,68,70,100))
    for index,bounds in enumerate(boxes):add_manual(value,bounds,f"frame:{index}")
    opening={"id":"opening:fit","source_semantic_id":"room","target_semantic_id":"corridor","bounds":[60,30,20,68,70,80],"contact_axis":"x"}
    proposal=VisportalValidator().fit_opening(value,opening,16);assert proposal.can_commit and proposal.metadata["structural_overlap"]==2
    assert proposal.metadata["base_bounds"]==opening["bounds"] and proposal.metadata["fitted_bounds"]==[63.5,28,18,64.5,72,82]
    assert proposal.metadata["seal"]=={"LEFT":"SEALED","RIGHT":"SEALED","TOP":"SEALED","BOTTOM":"SEALED","overall":"VALID"}
    assert PortalSealValidator().validate(value,proposal.metadata["fitted_bounds"],0,16).valid
    assert proposal.metadata["portal_face"]==4

def test_visportal_seal_requires_gap_free_edge_coverage_and_supports_any_plane():
    from dmd.project import PortalSealValidator
    value=project()
    # The left band has two separated supports. Any-overlap validation would
    # incorrectly accept it, but the middle of the perimeter is open.
    for index,bounds in enumerate(((60,28,18,68,32,36),(60,28,64,68,32,82),(60,68,18,68,72,82),(60,28,18,68,72,22),(60,28,78,68,72,82))):add_manual(value,bounds,f"partial:{index}")
    report=PortalSealValidator().validate(value,(63.5,28,18,64.5,72,82),0,16)
    assert report.left=="UNSEALED" and report.right==report.top==report.bottom=="SEALED" and report.overall=="UNSEALED"

    horizontal=project()
    for index,bounds in enumerate(((0,0,60,30,100,68),(70,0,60,100,100,68),(30,0,60,70,30,68),(30,70,60,70,100,68))):add_manual(horizontal,bounds,f"horizontal:{index}")
    opening={"id":"opening:horizontal","bounds":[30,30,60,70,70,68],"contact_axis":"z"}
    proposal=VisportalValidator().fit_opening(horizontal,opening,16,advanced=True)
    assert proposal.can_commit and proposal.metadata["thin_axis"]==2
    assert proposal.metadata["fitted_bounds"]==[28,28,63.5,72,72,64.5]
    assert proposal.metadata["seal"]["overall"]=="VALID" and proposal.metadata["portal_face"]==0

def test_visportal_unsealed_intersection_nearby_and_semantic_modes():
    from dmd.project import SemanticObject
    value=project();value.semantic_world.objects.extend((SemanticObject("a","A","ROOM",None),SemanticObject("b","B","ROOM",None)))
    opening={"id":"opening:advanced","source_semantic_id":"a","target_semantic_id":"b","bounds":[60,30,20,68,70,80],"contact_axis":"x"}
    preset=VisportalValidator().fit_opening(value,opening,16);assert not preset.can_commit and "VISPORTAL_PRESET_REQUIRES_ROOM_CORRIDOR" in {item.code for item in preset.diagnostics}
    advanced=VisportalValidator().fit_opening(value,opening,16,advanced=True);assert not advanced.can_commit and {item.code for item in advanced.diagnostics}>={"VISPORTAL_LEFT_UNSEALED","VISPORTAL_RIGHT_UNSEALED","VISPORTAL_TOP_UNSEALED","VISPORTAL_BOTTOM_UNSEALED"}
    value.physical_world.extensions.setdefault("org.doom-map-designer.technical-entities-v1",[]).append({"kind":"VISPORTAL","name":"existing","bounds":[63.5,28,18,64.5,72,82]})
    diagnostics=VisportalValidator().validate((63.5,28,18,64.5,72,82),16,opening,value,True);assert "VISPORTAL_INTERSECTS_EXISTING" in {item.code for item in diagnostics}
    nearby=VisportalValidator().validate((63.5,84,18,64.5,128,82),16,opening,value,True)
    assert "VISPORTAL_NEARBY_REDUNDANT" in {item.code for item in nearby}

def test_visportal_technical_and_decorative_brushes_cannot_fake_structural_seal():
    from dmd.project import PortalSealValidator
    value=project();bounds=(63.5,28,18,64.5,72,82)
    for index,box in enumerate(((60,0,0,68,30,100),(60,70,0,68,100,100),(60,30,0,68,70,20),(60,30,80,68,70,100))):
        add_manual(value,box,f"fake:{index}")
        value.physical_world.objects[-1].properties["decorative"]=True
    report=PortalSealValidator().validate(value,bounds,0,16)
    assert report.overall=="UNSEALED" and {report.left,report.right,report.top,report.bottom}=={"UNSEALED"}

def test_advanced_visportal_accepts_sealed_room_room_corridor_corridor_and_brush_contexts():
    from dmd.project import SemanticObject
    for kinds in (("ROOM","ROOM"),("CORRIDOR","CORRIDOR"),(None,None)):
        value=project()
        if kinds[0]:value.semantic_world.objects.extend((SemanticObject("a","A",kinds[0],None),SemanticObject("b","B",kinds[1],None)))
        for index,bounds in enumerate(((60,0,0,68,30,100),(60,70,0,68,100,100),(60,30,0,68,70,20),(60,30,80,68,70,100))):add_manual(value,bounds,f"advanced:{kinds[0]}:{index}")
        opening={"id":f"opening:{kinds[0]}","source_semantic_id":"a" if kinds[0] else None,"target_semantic_id":"b" if kinds[1] else None,"bounds":[60,30,20,68,70,80],"contact_axis":"x"}
        proposal=VisportalValidator().fit_opening(value,opening,16,advanced=True);assert proposal.can_commit and proposal.metadata["seal"]["overall"]=="VALID"

def test_fitted_visportal_exports_one_portal_surface_and_round_trips(tmp_path):
    from dmd.persistence.dmd_v1 import deserialize_project,serialize_project
    from dmd.project import SemanticObject
    value=project();value.semantic_world.objects.extend((SemanticObject("room","Room","ROOM",None,footprint=((0,0),(100,0),(100,100),(0,100)),height=100,thickness=8),SemanticObject("corridor","Corridor","CORRIDOR",None,footprint=((100,30),(180,30),(180,70),(100,70)),height=100,thickness=8)))
    for index,bounds in enumerate(((60,0,0,68,30,100),(60,70,0,68,100,100),(60,30,0,68,70,20),(60,30,80,68,70,100))):add_manual(value,bounds,f"export-frame:{index}")
    opening={"id":"opening:export","source_semantic_id":"room","target_semantic_id":"corridor","source":"Room","target":"Corridor","bounds":[60,30,20,68,70,80],"contact_axis":"x"};value.physical_world.openings.append(opening);proposal=VisportalValidator().fit_opening(value,opening,16);physical=BrushAuthoringService().physical_object(proposal,"Portal",provenance="TECHNICAL_VISPORTAL");entity=TechnicalEntityService().visportal(value,proposal.metadata["fitted_bounds"],physical.id,source_opening_id=opening["id"]);physical.properties.update({"technical_owner_id":entity["id"],"technical_role":"VISPORTAL_SURFACE","portal_seal":proposal.metadata["seal"]});from dmd.gui.commands import CreateVisportalTechnicalCommand;CreateVisportalTechnicalCommand(value,entity,physical).redo()
    restored=deserialize_project(serialize_project(value));text=Doom3MapExporter().export_project(restored.as_map_project(),tmp_path/"portal.map",include_player_start=False,include_light=False).read_text();assert text.count("textures/editor/visportal")==1 and text.count("brushDef3")==5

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
