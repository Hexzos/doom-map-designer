import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from copy import deepcopy
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from dmd.gui.main_window import MainWindow

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])
@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"gate_i.ini"),QSettings.Format.IniFormat));value.show();app.processEvents();yield value;value.close();app.processEvents()

def configured(window,app):
    obj=window.create_semantic_shape("REFERENCE");obj.kind="ROOM";obj.properties["semantic_resolved"]=True;window.selection.select(obj.id);command=window.create_deck_from_selection();window.workspace.set_workspace("ASSEMBLY");app.processEvents();return window.document.project.semantic_world.get(obj.id),command

def test_primary_information_hierarchy_and_advanced_visibility(window,app):
    obj,command=configured(window,app);panel=window.workspace.extrusion_panel;assert panel.deck.isVisible() and panel.height_preset.isVisible() and panel.thickness_preset.isVisible() and panel.floor_ceiling_preset.isVisible();assert panel.preview_button.isVisible() and panel.generate_button.isVisible();assert panel.advanced_group.isVisible() and panel.advanced_group.isCheckable() and not panel.advanced_group.isChecked();assert panel.deck.findData(command.deck.id)>=0


def test_fixed_action_bar_survives_secondary_navigation_and_small_height(window,app):
    configured(window,app);panel=window.workspace.extrusion_panel;panel.resize(310,360);app.processEvents()
    panel.advanced_group.setChecked(True);app.processEvents();assert panel.preview_button.isVisible() and panel.generate_button.isVisible()
    panel.advanced_group.setChecked(False);app.processEvents();assert panel.preview_button.isVisible() and panel.generate_button.isVisible()
    assert panel.findChildren(type(panel.preview_button)).count(panel.preview_button)==1 and panel.findChildren(type(panel.generate_button)).count(panel.generate_button)==1


def test_exact_wall_override_updates_primary_and_marks_preview_stale(window,app):
    configured(window,app);panel=window.workspace.extrusion_panel;panel.preview();assert panel.generate_button.isEnabled();panel.thickness.setValue(23);app.processEvents();assert panel.thickness_preset.currentText()=="Custom · 23 u" and panel.current_proposal is None and not panel.generate_button.isEnabled() and "PREVIEW_STALE" in panel.proposal_physical.text();panel.preview();assert panel.generate_button.isEnabled()

def test_preview_generate_undo_and_stale_rejection(window,app):
    configured(window,app);panel=window.workspace.extrusion_panel;physical=deepcopy(window.document.project.physical_world);panel.preview();assert panel.current_proposal and window.document.project.physical_world==physical;panel.height_preset.setCurrentText("Tall");assert panel.current_proposal is None
    before=deepcopy(window.document.project.physical_world)
    with pytest.raises(RuntimeError,match="PREVIEW_STALE"):panel.generate()
    assert window.document.project.physical_world==before;panel.preview();count=window.document.undo_stack.count();result=panel.generate();assert result.brush_count>0 and window.document.undo_stack.count()==count+1;window.document.undo_stack.undo();assert window.document.project.physical_world==before

def test_zero_deck_state_and_gate_j_reuse(window,app):
    window.document.new_project();window.workspace.set_workspace("ASSEMBLY");app.processEvents();panel=window.workspace.extrusion_panel;assert panel.deck.currentData() is None and "SVG Mode" in panel.deck.currentText();assert not panel.preview_button.isEnabled() and not panel.generate_button.isEnabled()
    with pytest.raises(ValueError,match="DECK_SELECTION_EMPTY"):panel.create_deck()

def test_tree_deck_selection_updates_2_5d(window,app):
    obj,command=configured(window,app);panel=window.workspace.extrusion_panel;window.selection.select(command.deck.id);app.processEvents();assert panel.deck.currentData()==command.deck.id
