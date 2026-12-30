import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QPointF,QSettings,Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QPushButton

from dmd.gui.commands import AcceptObjImportCommand
from dmd.gui.application import create_application
from dmd.gui.main_window import MainWindow
from dmd.gui.snapping import SnapMode
from dmd.project import ObjImportService
from dmd.persistence import deserialize_project,serialize_project

@pytest.fixture(scope="module")
def app():return create_application([])

@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m16.ini"),QSettings.Format.IniFormat));yield value;value.close();app.processEvents()

OBJ="""o Reference\ng Hull\nv 0 0 0\nv 64 0 0\nv 0 64 0\nvt 0 0\nvt 1 0\nvt 0 1\nvn 0 0 1\nusemtl reference/grid\nf 1/1/1 2/2/1 3/3/1\n"""

def add_mesh(window,tmp_path):
    path=tmp_path/"reference.obj";path.write_text(OBJ,encoding="utf-8");service=ObjImportService();source,session,mesh=service.candidate(service.parse(path));window.document.push(AcceptObjImportCommand(window.document.project,source,session,mesh,window.document.notify_content_changed));return mesh

def test_obj_import_is_real_file_action_and_global_panels_follow_selection(window,app,tmp_path):
    assert window.actions["import_obj"].isEnabled() and window.actions["import_obj"].text()=="Import OBJ…"
    mesh=add_mesh(window,tmp_path);window.selection.select(mesh.id);app.processEvents()
    assert window.project_panel.item_for_id(mesh.id) is not None
    assert "IMPORTED MESH" in window.inspector.title.text() and "SOURCE ONLY" in window.inspector.source.text()
    rows=[window.import_review.tree.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole) for i in range(window.import_review.tree.topLevelItemCount())];assert mesh.id in rows

def test_3d_exact_polygon_hit_rejects_aabb_only_hit(window):
    view=window.workspace.views["3D"];triangle=QPolygonF((QPointF(0,0),QPointF(100,0),QPointF(0,100)));view._geometry_hits=[(1,triangle,"mesh:test",None)]
    assert view._exact_hit(QPointF(20,20))[2]=="mesh:test"
    assert view._exact_hit(QPointF(90,90)) is None

def test_3d_mesh_gesture_is_independent_grid_aware_and_exact_undo_redo(window,app,tmp_path):
    mesh=add_mesh(window,tmp_path);window.selection.select(mesh.id);window.grid.set_value(16)
    window._transform_3d_selection("MOVE",(mesh.id,),(19,1,0),"gesture:a");window._transform_3d_selection("MOVE",(mesh.id,),(0,18,0),"gesture:b");current=lambda:next(value for value in window.document.project.imported_meshes if value.id==mesh.id);assert window.document.undo_stack.count()==3 and current().transform.position==(16,16,0)
    window.document.undo_stack.undo();assert current().transform.position==(16,0,0);window.document.undo_stack.undo();assert current().transform.position==(0,0,0);window.document.undo_stack.redo();window.document.undo_stack.redo();assert current().transform.position==(16,16,0)

def test_3d_cancelled_modal_transform_creates_no_history(window,app,tmp_path):
    mesh=add_mesh(window,tmp_path);view=window.workspace.views["3D"];window.selection.select(mesh.id);before=window.document.undo_stack.count();view._modal_transform={"operation":"MOVE","axis":"X","start":QPointF(10,10),"gesture_id":"cancelled"}
    from PySide6.QtGui import QKeyEvent
    view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress,Qt.Key.Key_Escape,Qt.KeyboardModifier.NoModifier));assert view._modal_transform is None and window.document.undo_stack.count()==before

def test_3d_camera_state_is_independent_persistent_and_invalid_state_is_safe(window,app):
    view=window.workspace.views["3D"];view.set_view("Perspective");view.navigation.orbit_perspective(37,-11);view._store_camera_state();expected=view.camera.position;restored=deserialize_project(serialize_project(window.document.project));view.set_project(restored);assert view.view_mode.value=="Perspective" and view.camera.position==expected
    restored.editor_state["spatial_camera_3d_v1"]["perspective"]["distance"]=float("nan");view.set_project(restored);assert all(value==value for value in view.camera.position)

def test_imported_mesh_renders_in_free_and_perspective(window,app,tmp_path):
    mesh=add_mesh(window,tmp_path);window.workspace.set_workspace("3D");window.show();view=window.workspace.views["3D"];window.selection.select(mesh.id);view.resize(640,480)
    for mode in ("Free","Perspective"):
        view.set_view(mode);view.frame_selection();app.processEvents();view.paintGL()
        assert any(hit[2]==mesh.id for hit in view._geometry_hits),mode

def test_3d_obj_tools_are_contextual_and_selection_driven(window,app,tmp_path):
    panel=window.tools_panel;assert not panel.mesh_tools.isVisible()
    mesh=add_mesh(window,tmp_path);window.workspace.set_workspace("3D");window.show();window.selection.select(mesh.id);app.processEvents()
    assert panel.mesh_tools.isVisible() and mesh.name in panel.mesh_selection.text()
    assert "vertices" in panel.mesh_counts.text() and "X " in panel.mesh_bounds.text()
    window.selection.clear();app.processEvents();assert not panel.mesh_tools.isVisible()

def test_3d_obj_numeric_transform_and_reset_are_one_undo_each(window,app,tmp_path):
    mesh=add_mesh(window,tmp_path);window.workspace.set_workspace("3D");window.show();window.selection.select(mesh.id);app.processEvents();panel=window.tools_panel;before=window.document.undo_stack.count();control=panel.mesh_transform.controls["POSITION:X"];assert control.slider.isVisible();control.field.setValue(64);control.committed.emit(64);current=lambda:next(item for item in window.document.project.imported_meshes if item.id==mesh.id);assert current().transform.position==(64,0,0) and window.document.undo_stack.count()==before+1
    panel.mesh_action_requested.emit("mesh_reset");assert current().transform.values()==(0,0,0,0,0,0,1,1,1) and window.document.undo_stack.count()==before+2
    window.document.undo_stack.undo();assert current().transform.position==(64,0,0);window.document.undo_stack.redo();assert current().transform.values()==(0,0,0,0,0,0,1,1,1)

def test_3d_obj_tool_buttons_start_shared_modal_gizmo(window,app,tmp_path):
    mesh=add_mesh(window,tmp_path);window.workspace.set_workspace("3D");window.show();window.selection.select(mesh.id);app.processEvents();view=window.workspace.views["3D"]
    for key,operation in (("mesh_move","MOVE"),("mesh_rotate","ROTATE"),("mesh_scale","SCALE")):
        window.tools_panel.mesh_action_requested.emit(key);assert view._modal_transform["operation"]==operation;view._modal_transform=None

def test_three_obj_moves_remain_three_history_transactions_and_snap_off_is_free(window,tmp_path):
    mesh=add_mesh(window,tmp_path);window.selection.select(mesh.id);window.snap.set_enabled(SnapMode.GRID,False);before=window.document.undo_stack.count()
    for index,delta in enumerate(((3.25,0,0),(0,4.5,0),(0,0,5.75))):window._transform_3d_selection("MOVE",(mesh.id,),delta,f"gesture:{index}")
    current=lambda:next(item for item in window.document.project.imported_meshes if item.id==mesh.id);assert current().transform.position==(3.25,4.5,5.75) and window.document.undo_stack.count()==before+3
    for _ in range(3):window.document.undo_stack.undo()
    assert current().transform.position==(0,0,0)
    for _ in range(3):window.document.undo_stack.redo()
    assert current().transform.position==(3.25,4.5,5.75)

def test_transformed_obj_pick_moves_and_visibility_is_atomic(window,app,tmp_path):
    mesh=add_mesh(window,tmp_path);window.workspace.set_workspace("3D");window.show();window.selection.select(mesh.id);view=window.workspace.views["3D"];view.set_view("Perspective");view.frame_selection();app.processEvents();view.paintGL();old=view._geometry_hits[0][1].boundingRect().center();assert view._exact_hit(old)[2]==mesh.id
    window._transform_3d_selection("MOVE",(mesh.id,),(256,0,0),"gesture:pick");view.paintGL();new=view._geometry_hits[0][1].boundingRect().center();assert view._exact_hit(new)[2]==mesh.id and view._exact_hit(old) is None
    before=window.document.undo_stack.count();window._set_3d_visibility("HIDE");assert not next(item for item in window.document.project.imported_meshes if item.id==mesh.id).visible and window.document.undo_stack.count()==before+1;view.paintGL();assert not any(hit[2]==mesh.id for hit in view._geometry_hits);window.document.undo_stack.undo();assert next(item for item in window.document.project.imported_meshes if item.id==mesh.id).visible

def test_obj_modal_preview_updates_geometry_and_tools_before_single_commit(window,app,tmp_path):
    imported=add_mesh(window,tmp_path);mesh=next(item for item in window.document.project.imported_meshes if item.id==imported.id);window.workspace.set_workspace("3D");window.show();window.selection.select(mesh.id);app.processEvents();view=window.workspace.views["3D"];source=view._mesh_world_vertices(mesh);view._modal_transform={"operation":"MOVE","axis":"X","values":(16,0,0),"gesture_id":"preview","start":QPointF()};preview=view._preview_vertices(mesh.id,source,view._center(source));view.transform_preview_changed.emit("MOVE",(mesh.id,),(16,0,0));app.processEvents()
    assert preview[0][0]==source[0][0]+16 and window.tools_panel.mesh_transform.controls["POSITION:X"].field.value()==16 and mesh.transform.position==(0,0,0)
    window._transform_3d_selection("MOVE",(mesh.id,),(16,0,0),"preview");assert mesh.transform.position==(16,0,0) and view._mesh_world_vertices(mesh)==preview

def test_3d_plane_gizmo_handles_exist_and_plane_preview_equals_commit(window,app,tmp_path):
    imported=add_mesh(window,tmp_path);mesh=next(item for item in window.document.project.imported_meshes if item.id==imported.id);window.workspace.set_workspace("3D");window.show();window.selection.select(mesh.id);view=window.workspace.views["3D"];view.set_view("Perspective");view.frame_selection();app.processEvents();view.paintGL()
    assert {name for name,_polygon in view._gizmo_handles}=={"X","Y","Z","XY","XZ","YZ"}
    source=view._mesh_world_vertices(mesh);view._modal_transform={"operation":"MOVE","axis":"XY","values":(16,32,0),"gesture_id":"plane-preview","start":QPointF()};preview=view._preview_vertices(mesh.id,source,view._center(source))
    assert preview[0]==(source[0][0]+16,source[0][1]+32,source[0][2])
    window._transform_3d_selection("MOVE",(mesh.id,),(16,32,0),"plane-preview")
    assert view._mesh_world_vertices(mesh)==preview

def test_map_export_warns_with_every_omitted_imported_mesh_name(window,tmp_path,monkeypatch):
    first=add_mesh(window,tmp_path);second=add_mesh(window,tmp_path)
    meshes=window.document.project.imported_meshes;meshes[-2].name="Reference Crane";meshes[-1].name="Reference Pipe"
    target=tmp_path/"omission.map";captured={}
    import dmd.gui.main_window as main_window_module
    monkeypatch.setattr(main_window_module.QFileDialog,"getSaveFileName",lambda *args:(str(target),"Doom 3 MAP (*.map)"))
    monkeypatch.setattr(main_window_module.QMessageBox,"warning",lambda _parent,title,message:captured.update(title=title,message=message))
    class ExportCapture:
        def export_project(self,project,path):captured.update(exported_mesh_count=len(getattr(project,"imported_meshes",())));return target
    monkeypatch.setattr(main_window_module,"Doom3MapExporter",ExportCapture)
    window.export_map_dialog()
    assert captured["message"].startswith("2 Imported Mesh(es) will not be exported to MAP")
    assert "Reference Crane" in captured["message"] and "Reference Pipe" in captured["message"]
    assert captured["exported_mesh_count"]==0

def test_visportal_ui_preview_cancel_accept_and_stale_revalidation(window,app):
    from dmd.core.geometry import create_box_brush
    from dmd.project import DMDProject,PhysicalObject,SemanticObject
    value=DMDProject.new("Portal UI")
    value.semantic_world.objects.extend((SemanticObject("room","Room","ROOM",None),SemanticObject("corridor","Corridor","CORRIDOR",None)))
    for index,bounds in enumerate(((60,0,0,68,30,100),(60,70,0,68,100,100),(60,30,0,68,70,20),(60,30,80,68,70,100))):
        value.physical_world.objects.append(PhysicalObject(f"frame:{index}",f"Frame {index}","BRUSH_GROUP",(create_box_brush(*bounds,"textures/common/caulk"),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":[f"brush:frame:{index}"]}))
    opening={"id":"opening:ui","source_semantic_id":"room","target_semantic_id":"corridor","bounds":[60,30,20,68,70,80],"contact_axis":"x"};value.physical_world.openings.append(opening)
    window.document.replace_project(value);window.workspace.set_workspace("BRUSH");window.selection.select(opening["id"]);before=serialize_project(value);count=window.document.undo_stack.count()
    window._run_brush_tool("create_visportal_from_opening");assert window._visportal_proposal.can_commit and serialize_project(value)==before
    window._run_brush_tool("cancel_visportal");assert window._visportal_proposal is None and serialize_project(value)==before and window.document.undo_stack.count()==count
    window._run_brush_tool("create_visportal_from_opening");value.physical_world.objects.pop();window._run_brush_tool("accept_visportal")
    assert window._visportal_proposal is None and window.document.undo_stack.count()==count
    value.physical_world.objects.append(PhysicalObject("frame:3","Frame 3","BRUSH_GROUP",(create_box_brush(60,30,80,68,70,100,"textures/common/caulk"),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:frame:3"]}))
    window._run_brush_tool("create_visportal_from_opening");assert window._visportal_proposal.can_commit
    window._run_brush_tool("accept_visportal");assert window.document.undo_stack.count()==count+1
    assert len([item for item in value.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if item.get("kind")=="VISPORTAL"])==1
    window.document.undo_stack.undo();assert window.document.undo_stack.count()==count+1 and not any(item.get("kind")=="VISPORTAL" for item in value.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()))
