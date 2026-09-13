import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QApplication

from dmd.core.deck import Deck
from dmd.gui.commands import CreateSemanticShapeCommand,DeleteSemanticShapesCommand,MoveVerticesCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.primitives import PRIMITIVE_PRESET_SIZE,PrimitiveShape,primitive_footprint
from dmd.project import DMDProject,display_kind


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


def project():
    value=DMDProject.new("M14.13 H1");value.add_deck(Deck("deck:ground","Ground",1,0));return value


def test_every_create_primitive_is_reference_and_uses_canonical_grid_dimensions():
    value=project();stack=QUndoStack()
    for requested in ("ROOM","CORRIDOR","SOLID","VOID","REFERENCE"):
        for shape,size in PRIMITIVE_PRESET_SIZE.items():
            footprint=primitive_footprint(shape,(0,0),size);command=CreateSemanticShapeCommand(value,requested,"deck:ground",footprint);stack.push(command);obj=command.created
            assert display_kind(obj.kind)=="REFERENCE" and obj.properties["semantic_resolved"] is False
            width=max(x for x,_ in obj.footprint)-min(x for x,_ in obj.footprint);height=max(y for _,y in obj.footprint)-min(y for _,y in obj.footprint)
            assert (width,height)==size and width%16==height%16==0
            if shape is PrimitiveShape.L_SHAPE:assert min(size[0]/3,size[1]/3)>=128
            if shape is PrimitiveShape.U_SHAPE:assert min(size[0]/4,size[1]/3)>=128


def test_create_palette_has_one_neutral_entry_per_shape(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"h1.ini"),QSettings.Format.IniFormat));palette=window.tools_panel.primitive_palette
    entries=[palette.item(index).data(256) for index in range(palette.count())]
    assert palette.count()==11 and len(PrimitiveShape)==6
    assert {shape for kind,shape,_sides in entries}=={shape.value for shape in PrimitiveShape}
    assert {kind for kind,_shape,_sides in entries}=={"REFERENCE"}
    assert all(word not in palette.item(index).text() for index in range(palette.count()) for word in ("Room","Corridor","Solid","Void"))
    window.close();app.processEvents()


def test_node_selection_toggle_and_multi_move_are_one_undo_step(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"nodes.ini"),QSettings.Format.IniFormat));window.document.project.add_deck(Deck("deck:ground","Ground",1,0));obj=window.create_semantic_shape("ROOM",PrimitiveShape.POLYGON);view=window.workspace.views["SVG"];window.set_svg_edit_mode("NODE");before=tuple(obj.footprint);window.document.undo_stack.clear();window.document.undo_stack.setClean()
    view.select_vertex(obj.id,0);view.select_vertex(obj.id,1,additive=True);view.select_vertex(obj.id,2,additive=True);assert len(view.selected_vertices)==3
    view.toggle_vertex(obj.id,1);assert view.selected_vertices=={(obj.id,0),(obj.id,2)};assert not window.document.dirty
    window.document.push(MoveVerticesCommand(window.document.project,obj.id,(0,2),16,0,window.document.notify_content_changed));assert window.document.undo_stack.count()==1
    assert obj.footprint[0][0]==before[0][0]+16 and obj.footprint[2][0]==before[2][0]+16 and obj.footprint[1]==before[1]
    window.document.undo_stack.undo();assert window.document.project.semantic_world.get(obj.id).footprint==before
    window.document.undo_stack.redo();assert window.document.project.semantic_world.get(obj.id).footprint[0][0]==before[0][0]+16
    window.close();app.processEvents()


def test_multi_delete_invalidates_view_and_restores_exact_objects(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"delete.ini"),QSettings.Format.IniFormat));window.document.project.add_deck(Deck("deck:ground","Ground",1,0));first=window.create_semantic_shape("ROOM",PrimitiveShape.RECTANGLE);second=window.create_semantic_shape("SOLID",PrimitiveShape.TRIANGLE);snapshots={obj.id:copy.deepcopy(obj) for obj in (first,second)};ids=tuple(snapshots);window.selection.set_selection(ids);before=window.document.undo_stack.count();window.delete_selected();app.processEvents()
    assert window.document.undo_stack.count()==before+1
    assert all(value not in {obj.id for obj in window.document.project.semantic_world.objects} for value in ids)
    assert all(value not in window.workspace.views["SVG"].items_by_id for value in ids)
    assert all(value not in {entry.object_id for entry in window.workspace.views["SVG"]._pick_entries()} for value in ids)
    window.document.undo_stack.undo();app.processEvents()
    for value,original in snapshots.items():
        restored=window.document.project.semantic_world.get(value);assert restored.id==original.id and restored.footprint==original.footprint and restored.kind==original.kind and restored.deck_id==original.deck_id and restored.properties==original.properties
        assert value in window.workspace.views["SVG"].items_by_id
    window.document.undo_stack.redo();app.processEvents();assert all(value not in window.workspace.views["SVG"].items_by_id for value in ids)
    window.close();app.processEvents()
