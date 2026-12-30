import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from copy import deepcopy
import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from dmd.gui.commands import TransformPhysicalGroupsCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.primitives import PrimitiveShape
from dmd.project import DeckPlacementPolicy,TechnicalEntityService

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

def test_integrated_ui_decks_preview_generate_validate_reload_and_edit(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"gate-n.ini"),QSettings.Format.IniFormat));window.show();app.processEvents();first=window.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);window.selection.select(first.id);window.assign_semantic_to_selection("ROOM");deck1=window.create_deck_from_selection();second=window.create_semantic_shape_at("REFERENCE",PrimitiveShape.RECTANGLE,512,0);window.selection.select(second.id);window.assign_semantic_to_selection("ROOM");deck2=window.create_deck_from_selection(DeckPlacementPolicy.AUTOMATIC_SAFE,16);assert deck1.deck.base_z==0 and deck2.deck.base_z==224
    panel=window.workspace.extrusion_panel;window.workspace.set_workspace("ASSEMBLY");panel.set_project(window.document.project);panel.deck.setCurrentIndex(panel.deck.findData(deck1.deck.id));window.selection.select(first.id);physical_before=deepcopy(window.document.project.physical_world);panel.preview();assert window.document.project.physical_world==physical_before;panel.height_preset.setCurrentText("Tall");assert panel.current_proposal is None
    with pytest.raises(RuntimeError,match="PREVIEW_STALE"):panel.generate()
    panel.preview();result=panel.generate();assert result.brush_count and window.document.project.physical_world.objects;window.document.undo_stack.undo();window.document.undo_stack.redo();service=TechnicalEntityService();service.all(window.document.project).append(service.point_light(window.document.project,(64,64,64),(96,96,96)));window.document.notify_content_changed();count=window.document.undo_stack.count();window._run_brush_tool("validate_physical_world");app.processEvents();assert window._validation_report.valid and window.document.undo_stack.count()==count
    path=tmp_path/"integrated.dmd";window.save_as(path);semantic_ids={o.id for o in window.document.project.semantic_world.objects};window.open_project(path);app.processEvents();assert {o.id for o in window.document.project.semantic_world.objects}==semantic_ids and all(window.document.project.semantic_world.get(value).id==value for value in semantic_ids) and len(window.document.project.decks)==2 and window.document.undo_stack.count()==0 and not window.selection.selected_ids and panel.current_proposal is None
    physical_id=window.document.project.physical_world.objects[0].id;before=deepcopy(window.document.project.physical_world);window.document.push(TransformPhysicalGroupsCommand(window.document.project,(physical_id,),"MOVE",(0,0,8),window.document.notify_content_changed));assert window.document.project.physical_world!=before;window.document.undo_stack.undo();assert window.document.project.physical_world==before;window.document.undo_stack.redo();assert window.document.project.physical_world!=before;window.close();app.processEvents()
