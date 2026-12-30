import copy
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.core.deck import Deck
from dmd.gui.commands import GeneratePhysicalGeometryCommand,MoveVectorObjectCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.primitives import PrimitiveShape
from dmd.gui.snapping import AUTOSNAP_TOLERANCE_PX,AutoSnapService
from dmd.persistence import deserialize_project,serialize_project
from dmd.project import (DEFAULT_HEIGHT_PRESET,DEFAULT_WALL_THICKNESS,HEIGHT_PRESETS,BoundaryConnectionService,
    BoundaryConnectionState,ConfigureExtrusionCommand,DMDProject,ExtrusionWorkflowService,SemanticObject,
    SetDeckBaseZCommand,dmd_created_properties,preset_for_height,z_offset)


def shape(object_id,kind,x0,y0,x1,y1,deck="deck:ground"):
    return SemanticObject(object_id,object_id,kind,deck,footprint=((x0,y0),(x1,y0),(x1,y1),(x0,y1)),height=160,thickness=16,construction="AUTO",properties=dmd_created_properties())


def project():
    value=DMDProject.new("M14.10",project_id="project:m14-10");value.add_deck(Deck("deck:ground","Deck 1",1,0));value.add_deck(Deck("deck:upper","Deck 2",2,320));value.semantic_world.objects.extend((shape("room:a","ROOM",0,0,320,240),shape("corridor:a","CORRIDOR",80,240,240,600),shape("solid:a","SOLID",400,0,496,96),shape("reference:a","REFERENCE",600,0,700,100)));BoundaryConnectionService().refresh_project(value);return value


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


def test_central_preset_registry_default_and_custom_resolution():
    assert [(item.key,item.value) for item in HEIGHT_PRESETS]==[("LOW",128),("STANDARD",160),("TALL",256),("LARGE",384),("INDUSTRIAL",512),("CUSTOM",None)];assert DEFAULT_HEIGHT_PRESET=="STANDARD" and DEFAULT_WALL_THICKNESS==16
    service=ExtrusionWorkflowService();assert service.resolve_height("STANDARD")==160 and service.resolve_height("CUSTOM",176)==176 and preset_for_height(176).key=="CUSTOM"


def test_express_discovers_only_valid_extrudable_and_infers_construction():
    value=project();service=ExtrusionWorkflowService();changes=service.express_changes(value,"deck:ground","STANDARD");assert set(changes)=={"room:a","corridor:a","solid:a"};assert changes["room:a"]["construction"]=="HOLLOW" and changes["corridor:a"]["construction"]=="HOLLOW" and changes["solid:a"]["construction"]=="SOLID" and all(item["height"]==160 for item in changes.values())


def test_express_compound_configuration_is_one_undo_and_preserves_physical():
    value=project();service=ExtrusionWorkflowService();physical=copy.deepcopy(value.physical_world);from PySide6.QtGui import QUndoStack
    stack=QUndoStack();stack.push(ConfigureExtrusionCommand(value,service.express_changes(value,"deck:ground","TALL")));assert stack.count()==1 and all(value.semantic_world.get(object_id).height==256 for object_id in service.summary(value,"deck:ground").configured_ids) and value.physical_world==physical;stack.undo();assert not service.summary(value,"deck:ground").configured_ids;stack.redo();assert len(service.summary(value,"deck:ground").configured_ids)==3


def test_manual_bulk_height_z_offset_and_multiple_heights_same_deck():
    value=project();service=ExtrusionWorkflowService();from PySide6.QtGui import QUndoStack
    stack=QUndoStack();stack.push(ConfigureExtrusionCommand(value,service.manual_changes(value,("room:a","corridor:a"),"CUSTOM",192,32)));stack.push(ConfigureExtrusionCommand(value,service.manual_changes(value,("solid:a",),"LOW",z_value=0)));assert value.semantic_world.get("room:a").height==192 and value.semantic_world.get("corridor:a").height==192 and value.semantic_world.get("solid:a").height==128;assert value.semantic_world.get("room:a").base_z==32 and z_offset(value,value.semantic_world.get("room:a"))==32
    stack.undo();assert service.summary(value,"deck:ground").pending_ids==("solid:a",);stack.redo();assert not service.summary(value,"deck:ground").pending_ids


def test_deck_base_z_moves_composition_preserving_offsets_and_undo():
    value=project();service=ExtrusionWorkflowService();from PySide6.QtGui import QUndoStack
    stack=QUndoStack();stack.push(ConfigureExtrusionCommand(value,service.manual_changes(value,("room:a",),"TALL",z_value=32)));stack.push(SetDeckBaseZCommand(value,"deck:ground",128));assert value.decks[0].base_z==128 and value.semantic_world.get("room:a").base_z==160 and z_offset(value,value.semantic_world.get("room:a"))==32;stack.undo();assert value.semantic_world.get("room:a").base_z==32


def test_preview_is_non_destructive_and_vertically_faithful():
    value=project();service=ExtrusionWorkflowService();ConfigureExtrusionCommand(value,service.manual_changes(value,("room:a",),"LARGE",z_value=32)).redo();before=copy.deepcopy(value.physical_world);scene=service.preview(value,"deck:ground");volume=next(item for item in scene.volumes if item.object_id=="room:a");assert volume.bounds==(0,0,32,320,240,416) and volume.representation=="HOLLOW_SHELL" and value.physical_world==before


def test_pending_generation_blocks_then_existing_backend_commits_transactionally():
    value=project();service=ExtrusionWorkflowService();ConfigureExtrusionCommand(value,service.manual_changes(value,("room:a",),"STANDARD")).redo()
    with pytest.raises(RuntimeError,match="NO_EXTRUSION_CONFIGURATION"):service.proposal(value,"deck:ground")
    ConfigureExtrusionCommand(value,service.express_changes(value,"deck:ground","STANDARD")).redo();proposal=service.proposal(value,"deck:ground");assert proposal.can_commit;before=serialize_project(value);command=GeneratePhysicalGeometryCommand(value,proposal);command.redo();assert len(value.physical_world.objects)==3 and all(item.properties["generator"]=="M14.3_EXISTING_BACKEND" for item in value.physical_world.objects);command.undo();assert serialize_project(value)==before;command.redo();assert len(value.physical_world.objects)==3


def test_persistence_preserves_custom_vertical_composition_ids_and_extensions():
    value=project();service=ExtrusionWorkflowService();ConfigureExtrusionCommand(value,service.manual_changes(value,("room:a","corridor:a"),"CUSTOM",176,24)).redo();value.extensions["unknown.m14-10"]={"preserve":True};payload=serialize_project(value);clone=deserialize_project(payload);assert serialize_project(clone)==payload and clone.semantic_world.get("room:a").id=="room:a" and clone.semantic_world.get("room:a").height==176 and z_offset(clone,clone.semantic_world.get("room:a"))==24 and clone.extensions["unknown.m14-10"]=={"preserve":True}


def test_autosnap_vertex_edge_candidates_tolerance_and_bypass():
    moving=shape("moving","CORRIDOR",0,0,10,10);target=shape("target","ROOM",15,0,25,20);service=AutoSnapService();identity=lambda point:point
    candidate=service.resolve((moving,),(target,),(4,0),identity);assert candidate and candidate.kind in {"VERTEX_VERTEX","EDGE_EDGE"} and candidate.delta==(5,0)
    assert service.resolve((moving,),(target,),(-20,0),identity) is None and service.resolve((moving,),(target,),(4,0),identity,bypass=True) is None and service.resolve((moving,),(target,),(4,0),identity,enabled=False) is None and AUTOSNAP_TOLERANCE_PX==8


def test_autosnap_grabbed_anchor_projects_to_finite_edge_without_teleport():
    moving=shape("moving","CORRIDOR",0,0,20,20);target=shape("target","ROOM",100,0,120,200);service=AutoSnapService();identity=lambda point:point
    candidate=service.resolve((moving,),(target,),(77,73),identity,source_anchor=(20,0),source_id=moving.id)
    assert candidate and candidate.kind=="VERTEX_EDGE" and candidate.point==(100,73) and candidate.delta==(80,73)
    assert service.resolve((moving,),(target,),(10,0),identity,source_anchor=(20,0),source_id=moving.id) is None


def test_autosnap_vertex_endpoint_has_priority_and_exact_delta():
    moving=shape("moving","CORRIDOR",0,0,20,20);target=shape("target","ROOM",100,0,120,200);service=AutoSnapService();identity=lambda point:point
    candidate=service.resolve((moving,),(target,),(77,197),identity,source_anchor=(20,0),source_id=moving.id)
    assert candidate.kind=="VERTEX_VERTEX" and candidate.point==(100,200) and candidate.delta==(80,200)


def test_autosnap_screen_space_locked_reference_no_rotation_scale_or_weld():
    moving=shape("moving","CORRIDOR",0,0,10,10);target=shape("locked","ROOM",15,0,25,20);target.properties["authoring_locked"]=True;before=(moving.id,moving.kind,moving.footprint,target.footprint);candidate=AutoSnapService().resolve((moving,),(target,),(4,0),lambda point:(point[0]*2,point[1]*2));assert candidate and candidate.delta==(5,0);moved=tuple((x+candidate.delta[0],y+candidate.delta[1]) for x,y in moving.footprint);assert (moving.id,moving.kind,target.footprint)==(before[0],before[1],before[3]) and moved!=moving.footprint


def test_autosnap_incompatible_edges_do_not_rotate_and_exact_topology_is_downstream():
    value=DMDProject.new("AutoSnap");value.add_deck(Deck("deck:ground","Deck",1,0));room=shape("room","ROOM",0,0,100,100);corridor=shape("corridor","CORRIDOR",25,105,75,200);value.semantic_world.objects.extend((room,corridor));candidate=AutoSnapService().resolve((corridor,),(room,),(0,-4),lambda point:point);assert candidate and candidate.delta==(0,-5);old_ids=(room.id,corridor.id);MoveVectorObjectCommand(value,corridor.id,*candidate.delta).redo();BoundaryConnectionService().refresh_project(value);relation=next(item for item in value.semantic_world.relationships if item.get("contract")=="SVG_AUTHORING_V2");assert relation["relationship"]==BoundaryConnectionState.EXACT.value and relation["opening_eligible"] and (room.id,corridor.id)==old_ids


def test_viewport_autosnap_commit_preserves_exact_non_grid_delta(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"autosnap.ini"),QSettings.Format.IniFormat));value=DMDProject.new("AutoSnap Commit");value.add_deck(Deck("deck:ground","Deck",1,0));room=shape("room","ROOM",0,0,100,100);corridor=shape("corridor","CORRIDOR",25,105,75,200);value.semantic_world.objects.extend((room,corridor));window.document.project=value;window.document.project_changed.emit(value);window.selection.select(corridor.id);view=window.workspace.views["SVG"];view.move_selected(0,-5,window.document,"autosnap-release",snap_to_grid=False);assert corridor.footprint[0]==(25,100);relation=next(item for item in value.semantic_world.relationships if item.get("contract")=="SVG_AUTHORING_V2");assert relation["relationship"]=="EXACT" and relation["opening_eligible"];window.document.undo_stack.undo();assert corridor.footprint[0]==(25,105);window.document.undo_stack.redo();assert corridor.footprint[0]==(25,100);window.close();app.processEvents()


def test_2_5d_gui_express_manual_pending_and_non_destructive_preview(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"m14-10.ini"),QSettings.Format.IniFormat));window.document.project=project();window.document.project_changed.emit(window.document.project);app.processEvents();panel=window.workspace.extrusion_panel;assert window.workspace_actions["ASSEMBLY"].text()=="2.5D" and panel.advanced_group.isCheckable() and not panel.advanced_group.isChecked();panel.select_pending();assert set(window.selection.selected_ids)=={"room:a","corridor:a","solid:a"};window.selection.clear();physical=copy.deepcopy(window.document.project.physical_world);scene=panel.preview();previewed=panel.current_proposal;assert scene.volumes and previewed is panel.preview_view.brush_proposal and window.document.project.physical_world==physical and not panel.service.summary(window.document.project,"deck:ground").pending_ids;result=panel.generate();assert result.brush_count==previewed.proposed_brush_count and panel.current_proposal is None;window.close();app.processEvents()


def test_generate_brush_is_one_large_persistent_primary_action(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"m14-10-primary.ini"),QSettings.Format.IniFormat));window.document.project=project();window.document.project_changed.emit(window.document.project);app.processEvents();panel=window.workspace.extrusion_panel
    assert panel.generate_button.parent() is not panel.tabs and panel.manual_generate is panel.generate_button and panel.generate_button.objectName()=="primaryGenerateBrushButton" and panel.generate_button.minimumHeight()>=52
    assert panel.generate_button.parent() is panel.preview_button.parent() and panel.generate_button.parent() is not panel.tabs
    panel.advanced_group.setChecked(True);assert not panel.generate_button.isHidden()
    panel.advanced_group.setChecked(False);assert not panel.generate_button.isHidden()
    window.close();app.processEvents()


def test_void_auto_creates_explicit_persistent_reservation_without_brushes():
    value=project();void=shape("void:a","VOID",520,160,600,240);void.height=0;void.thickness=0;value.semantic_world.objects.append(void);service=ExtrusionWorkflowService();changes=service.manual_changes(value,(void.id,),"STANDARD");assert changes[void.id]["construction"]=="AUTO" and changes[void.id]["thickness"]==0
    ConfigureExtrusionCommand(value,service.express_changes(value,"deck:ground","STANDARD")).redo();proposal=service.proposal(value,"deck:ground");unit=next(item for item in proposal.units if item.semantic_object_id==void.id);assert unit.physical_object.kind=="VOID_RESERVATION" and unit.brush_count==0 and unit.physical_object.properties["construction"]=="VOID"
    GeneratePhysicalGeometryCommand(value,proposal).redo();key="org.doom-map-designer.void-reservations-v1";assert value.physical_world.extensions[key][0]["semantic_object_id"]==void.id;clone=deserialize_project(serialize_project(value));assert clone.physical_world.extensions[key]==value.physical_world.extensions[key]


def test_bulk_semantic_reassignment_is_one_undo_redo_and_persistent(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"semantics.ini"),QSettings.Format.IniFormat));window.document.project=project();window.document.project_changed.emit(window.document.project);window.selection.set_selection(("room:a","corridor:a"));before=serialize_project(window.document.project);window.assign_semantic_to_selection("VOID");assert {obj.kind for obj in window.inspector.objects}=={"VOID"};window.document.undo_stack.undo();assert serialize_project(window.document.project)==before;window.document.undo_stack.redo();payload=serialize_project(window.document.project);assert {deserialize_project(payload).semantic_world.get(value).kind for value in ("room:a","corridor:a")}=={"VOID"};window.close();app.processEvents()


def test_reference_only_primitive_catalog_supports_every_required_shape(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"primitives.ini"),QSettings.Format.IniFormat));window.document.project.add_deck(Deck("deck:ground","Deck",1,0));created=[]
    for kind in ("ROOM","CORRIDOR","SOLID","VOID","REFERENCE"):
        for primitive in PrimitiveShape:created.append(window.create_semantic_shape(kind,primitive))
    from dmd.project import display_kind
    assert len(created)==30 and {(display_kind(obj.kind),obj.properties["primitive_shape"]) for obj in created}=={("REFERENCE",shape.value) for shape in PrimitiveShape};assert all(len(obj.footprint)>=3 for obj in created);window.close();app.processEvents()


def test_y_up_view_matches_authoritative_dmd_and_map_coordinate_space(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"orientation.ini"),QSettings.Format.IniFormat));window.document.project=project();window.document.project_changed.emit(window.document.project);view=window.workspace.views["SVG"];assert view.transform().m22()<0 and window.document.project.semantic_world.get("room:a").footprint[2]==(320,240);window.close();app.processEvents()


def test_room_corridor_opening_reconstructs_both_physical_boundaries():
    from dmd.core.connector_validation import brush_bounds
    value=DMDProject.new("Bilateral CSG");value.add_deck(Deck("deck:ground","Deck",1,0));room=shape("room","ROOM",0,0,100,100);corridor=SemanticObject("corridor","Bent Corridor","CORRIDOR","deck:ground",footprint=((25,100),(75,100),(75,200),(150,200),(150,250),(25,250)),height=128,thickness=8,construction="AUTO",properties=dmd_created_properties());room.height=128;room.thickness=8;value.semantic_world.objects.extend((room,corridor));BoundaryConnectionService().refresh_project(value);service=ExtrusionWorkflowService();ConfigureExtrusionCommand(value,service.express_changes(value,"deck:ground","STANDARD",thickness=8)).redo();proposal=service.proposal(value,"deck:ground");assert proposal.can_commit and proposal.opening_records[0]["physical_csg"]=="RESOLVED_PRE_HOLLOW" and proposal.opening_records[0]["width"]==50;GeneratePhysicalGeometryCommand(value,proposal).redo();physical=next(item for item in value.physical_world.objects if item.semantic_object_id=="corridor")
    def occupies_doorway(brush):
        bounds=brush_bounds(brush);return bounds.min_x<50<bounds.max_x and bounds.min_y<=100<=bounds.max_y and bounds.min_z<64<bounds.max_z
    assert not any(occupies_doorway(brush) for brush in physical.brushes)
    wall_brushes=[brush for brush in physical.brushes if brush_bounds(brush).min_z<64<brush_bounds(brush).max_z]
    assert wall_brushes and all(sum(abs(value)>1e-6 for value in (plane.a,plane.b,plane.c))==1 for brush in wall_brushes for plane in brush.planes),"Resolved rectilinear boundaries must not introduce diagonal/sliver cap planes"
    def contains(brush,point):
        bounds=brush_bounds(brush);return all(lo-1e-6<=value<=hi+1e-6 for value,lo,hi in zip(point,(bounds.min_x,bounds.min_y,bounds.min_z),(bounds.max_x,bounds.max_y,bounds.max_z)))
    room_physical=next(item for item in value.physical_world.objects if item.semantic_object_id=="room")
    assert any(contains(brush,(17,96,64)) for brush in room_physical.brushes) and any(contains(brush,(83,96,64)) for brush in room_physical.brushes)
    assert not any(contains(brush,(50,96,64)) for brush in physical.brushes)
    for semantic_id in ("room","corridor"):
        semantic=value.semantic_world.get(semantic_id);xs=[point[0] for point in semantic.footprint];ys=[point[1] for point in semantic.footprint]
        for brush in next(item for item in value.physical_world.objects if item.semantic_object_id==semantic_id).brushes:
            bounds=brush_bounds(brush);assert bounds.min_x>=min(xs)-1e-6 and bounds.max_x<=max(xs)+1e-6 and bounds.min_y>=min(ys)-1e-6 and bounds.max_y<=max(ys)+1e-6


def test_two_room_corridor_connections_use_ids_when_reference_names_collide():
    from dmd.core.connector_validation import brush_bounds
    value=DMDProject.new("Repeated Reference Names");value.add_deck(Deck("deck:ground","Deck",1,0));left=shape("room:left","ROOM",0,0,128,128);corridor=shape("corridor:middle","CORRIDOR",128,32,256,96);right=shape("room:right","ROOM",256,0,384,128)
    for item in (left,corridor,right):item.name="DMD Reference";item.height=128;item.thickness=8
    value.semantic_world.objects.extend((left,corridor,right));BoundaryConnectionService().refresh_project(value);service=ExtrusionWorkflowService();ConfigureExtrusionCommand(value,service.express_changes(value,"deck:ground","STANDARD",thickness=8)).redo();proposal=service.proposal(value,"deck:ground")
    assert proposal.can_commit and {(record["source_semantic_id"],record["target_semantic_id"]) for record in proposal.opening_records}=={("corridor:middle","room:left"),("corridor:middle","room:right")}
    GeneratePhysicalGeometryCommand(value,proposal).redo();physical={item.semantic_object_id:item for item in value.physical_world.objects}
    def occupied(owner,point):
        return any((bounds:=brush_bounds(brush)).min_x-1e-6<=point[0]<=bounds.max_x+1e-6 and bounds.min_y-1e-6<=point[1]<=bounds.max_y+1e-6 and bounds.min_z-1e-6<=point[2]<=bounds.max_z+1e-6 for brush in physical[owner].brushes)
    assert not occupied("room:left",(124,64,64)) and not occupied("room:right",(260,64,64))
    assert not occupied("corridor:middle",(132,64,64)) and not occupied("corridor:middle",(252,64,64))


def test_narrow_corridor_warns_with_estimated_clear_width_without_claiming_gameplay_guarantee():
    from dmd.project import AuthoringReadinessService
    value=DMDProject.new("Narrow Corridor");value.add_deck(Deck("deck:ground","Deck",1,0));corridor=shape("corridor","CORRIDOR",0,0,96,256);corridor.thickness=16;value.semantic_world.objects.append(corridor);result=AuthoringReadinessService().evaluate(value,corridor);diagnostic=next(item for item in result.diagnostics if item.code=="CORRIDOR_GAMEPLAY_WIDTH_WARNING");assert result.ready and result.status.value=="WARNING" and "96 u" in diagnostic.message and "generation remains allowed" in diagnostic.message
