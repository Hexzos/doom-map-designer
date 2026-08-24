import copy
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.viewports import VectorEditMode
from dmd.persistence import DmdProjectStore
from dmd.project import AssemblyPreviewService,EditableGeometryService,display_kind


ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"examples"/"projects"/"dmd_m14_reference.dmd"


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14_1.ini"),QSettings.Format.IniFormat));value.open_project(REFERENCE);yield value;value.close();app.processEvents()


def test_object_and_node_modes_expose_nodes_only_when_needed(window):
    view=window.workspace.views["SVG"];window.selection.select("semantic:m14-room");assert view.edit_mode is VectorEditMode.OBJECT and not view.node_items
    window.set_svg_edit_mode("NODE");assert view.edit_mode is VectorEditMode.NODE and len(view.node_items)==4
    view.select_vertex("semantic:m14-room",1);assert view.selected_vertices=={("semantic:m14-room",1)}
    window.set_svg_edit_mode("OBJECT");assert not view.node_items


def test_inspector_exact_transform_fields_use_undoable_commands(window):
    window.selection.select("semantic:m14-room");obj=window.inspector.object;identity=(obj.id,obj.kind,obj.deck_id,obj.construction)
    window.inspector.x.setValue(32);window.inspector.x.editingFinished.emit();window.inspector.y.setValue(48);window.inspector.y.editingFinished.emit();window.inspector.width.setValue(512);window.inspector.width.editingFinished.emit();window.inspector.geometry_height.setValue(384);window.inspector.geometry_height.editingFinished.emit();metrics=EditableGeometryService().validate(obj).metrics;assert metrics.bounds[:2]==(32,48) and (metrics.width,metrics.height)==(512,384)
    window.inspector.rotation.setValue(45);window.inspector.rotation.editingFinished.emit();window.inspector.scale_x.setValue(.5);window.inspector.scale_x.editingFinished.emit();assert obj.properties["rotation_degrees"]==45 and obj.properties["scale_x"]==.5
    assert (obj.id,obj.kind,obj.deck_id,obj.construction)==identity and window.document.dirty
    while window.document.undo_stack.canUndo():window.document.undo_stack.undo()
    assert obj.footprint==((192,0),(384,0),(384,128),(192,128))


@pytest.mark.parametrize("grid",(16,8,4,2,1))
def test_node_and_object_edits_snap_to_active_grid(window,grid):
    view=window.workspace.views["SVG"];window.grid.set_value(grid);window.selection.select("semantic:m14-room");obj=window.document.project.semantic_world.get("semantic:m14-room");view.move_vertex(obj.id,0,193.3,3.1,window.document);assert obj.footprint[0]==(round(193.3/grid)*grid,round(3.1/grid)*grid);window.document.undo_stack.undo();view.move_selected(grid+.4,grid+.4,window.document);assert obj.footprint[0]==(192+grid,grid)


def test_node_add_delete_edge_move_and_chamfer_update_viewport(window):
    view=window.workspace.views["SVG"];window.selection.select("semantic:m14-room");obj=window.document.project.semantic_world.get("semantic:m14-room");view.set_edit_mode("NODE");view.add_vertex(obj.id,0,window.document);assert len(obj.footprint)==5;view.move_edge(obj.id,1,16,0,window.document);assert EditableGeometryService().validate(obj).valid;view.delete_vertex(obj.id,1,window.document);assert len(obj.footprint)==4;view.chamfer_corner(obj.id,0,16,window.document);assert len(obj.footprint)==5


def test_semantic_first_create_duplicate_mirror_and_delete_update_tree(window):
    room=window.create_semantic_shape("ROOM");solid=window.create_semantic_shape("SOLID");void=window.create_semantic_shape("VOID");reference=window.create_semantic_shape("REFERENCE");corridor=window.create_semantic_shape("CORRIDOR")
    assert [(display_kind(obj.kind),obj.deck_id) for obj in (room,solid,void,reference,corridor)]==[("ROOM","deck_ground"),("SOLID","deck_ground"),("VOID","deck_ground"),("REFERENCE","deck_ground"),("CORRIDOR","deck_ground")]
    assert solid.construction=="SOLID" and all(window.project_panel.item_for_id(obj.id) for obj in (room,solid,void,reference,corridor))
    window.selection.select(room.id);duplicate=window.duplicate_selected();assert duplicate.id!=room.id and window.project_panel.item_for_id(duplicate.id);window.mirror_selected("X");window.mirror_selected("Y");assert EditableGeometryService().validate(duplicate).valid;window.delete_selected();assert window.project_panel.item_for_id(duplicate.id) is None;window.document.undo_stack.undo();assert window.project_panel.item_for_id(duplicate.id)


def test_locked_object_is_selectable_inspectable_and_actions_fail(window):
    object_id="semantic:m14-committed";window.selection.select(object_id);assert window.inspector.object.id==object_id and not window.inspector.x.isEnabled()
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):window.workspace.views["SVG"].move_vertex(object_id,0,16,16,window.document)
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):window.workspace.views["SVG"].delete_object(object_id,window.document)


def test_invalid_node_edit_blocks_assembly_but_remains_safe_and_undoable(window):
    project=window.document.project;physical=copy.deepcopy(project.physical_world);obj=project.semantic_world.get("semantic:m14-room");view=window.workspace.views["SVG"];window.selection.select(obj.id);view.move_vertex(obj.id,0,*obj.footprint[2],window.document);assert "INVALID" in window.inspector.geometry_status.text() and window.inspector.status.text()=="NO";assert all(volume.object_id!=obj.id for volume in window.workspace.views["ASSEMBLY"].preview_scene.volumes);assert project.physical_world==physical
    window.document.undo_stack.undo();assert window.inspector.geometry_status.text()=="SVG Valid" and any(volume.object_id==obj.id for volume in window.workspace.views["ASSEMBLY"].preview_scene.volumes)


def test_geometry_edit_and_created_shape_persist_with_provenance(window,tmp_path):
    source=window.document.project.semantic_world.get("semantic:m14-room");window.selection.select(source.id);window.workspace.views["SVG"].resize_object(source.id,320,224,window.document);created=window.create_semantic_shape("SOLID");window.document.project.extensions["unknown.m14_1"]={"preserve":True};path=tmp_path/"M14.1 geometry round trip.dmd";window.save_as(path);window.open_project(path);loaded=window.document.project
    assert EditableGeometryService().validate(loaded.semantic_world.get(source.id)).metrics.width==320
    restored=loaded.semantic_world.get(created.id);assert restored.source_id is None and restored.properties["geometry_origin"]=="DMD" and loaded.extensions["unknown.m14_1"]=={"preserve":True}
    assert DmdProjectStore().open(path).semantic_world.get(created.id).id==created.id


def test_assembly_live_update_never_mutates_physical_world(window):
    project=window.document.project;before=copy.deepcopy(project.physical_world);obj=project.semantic_world.get("semantic:m14-room");first={item.object_id:item for item in AssemblyPreviewService().build(project).volumes}[obj.id];window.workspace.views["SVG"].resize_object(obj.id,first.bounds[3]-first.bounds[0]+64,first.bounds[4]-first.bounds[1]+32,window.document);second={item.object_id:item for item in window.workspace.views["ASSEMBLY"].preview_scene.volumes}[obj.id]
    assert second.bounds!=first.bounds and project.physical_world==before


def test_svg_toolbar_and_create_geometry_actions_are_exposed(window):
    assert window.actions["object_mode"].isCheckable() and window.actions["node_mode"].isCheckable()
    assert all(key in window.actions for key in ("duplicate","mirror_x","mirror_y","delete_geometry","chamfer","radius"))
