import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from copy import deepcopy
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from dmd.core.deck import Deck
from dmd.gui.main_window import MainWindow
from dmd.project import DMDProject,SemanticObject,deck_physical_extents,relative_deck_base_z


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


def room(object_id,deck,base=0,height=160,thickness=16):
    return SemanticObject(object_id,object_id,"ROOM",deck,footprint=((0,0),(256,0),(256,256),(0,256)),base_z=base,height=height,thickness=thickness,construction="HOLLOW",properties={"geometry_closed":True,"semantic_resolved":True,"deck_resolved":True})


def project():
    value=DMDProject.new("M15.8.4");value.decks=[Deck("lower","Deck 1",1,0),Deck("upper","Deck 2",2,400)];value.semantic_world.objects=[room("lower-room","lower"),room("upper-room","upper",400)];return value


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8-4.ini"),QSettings.Format.IniFormat));value.document.project=project();value.document.project_changed.emit(value.document.project);value.workspace.set_workspace("ASSEMBLY");value.show();app.processEvents();yield value;value.close();app.processEvents()


def test_focused_real_2_5d_ui_has_one_configuration_and_fixed_actions(window):
    panel=window.workspace.extrusion_panel
    assert panel.advanced_group.isCheckable() and not panel.advanced_group.isChecked()
    assert panel.preview_button.text()=="Preview Extrusion" and panel.generate_button.text()=="Generate Brushes"
    assert panel.preview_button.parent() is panel.generate_button.parent() and not window.workspace.assembly_mode.isVisible()
    assert panel.preview_button.isEnabled() and not panel.generate_button.isEnabled()
    layout=panel.layout();action=panel.preview_button.parent();assert layout.indexOf(action)<layout.indexOf(panel.secondary_tabs)


def test_presets_and_exact_overrides_are_bidirectional_and_stale(window,app):
    panel=window.workspace.extrusion_panel;panel.preview();assert panel.generate_button.isEnabled()
    panel.thickness.setValue(23);panel.slab_thickness.setValue(11);app.processEvents()
    assert panel.thickness_preset.currentText()=="Custom · 23 u" and panel.floor_ceiling_preset.currentText()=="Custom · 11 u"
    assert panel.current_proposal is None and not panel.generate_button.isEnabled() and panel.action_state.text()=="Preview is outdated."
    panel.height_preset.setCurrentText("Tall");assert panel.custom_height.value()==256


def test_relative_above_below_zero_positive_and_manual_base_z(window):
    panel=window.workspace.extrusion_panel;panel.deck.setCurrentIndex(panel.deck.findData("upper"));panel.reference_deck.setCurrentIndex(panel.reference_deck.findData("lower"));panel.custom_height.setValue(160);panel.slab_thickness.setValue(16)
    assert deck_physical_extents(window.document.project,"lower")==(-16,176)
    panel.placement.setCurrentText("Above");panel.margin_mode.setCurrentText("Exact");panel.margin.setValue(0);assert panel.apply_vertical_placement()==176
    panel.margin.setValue(24);assert panel.apply_vertical_placement()==200
    panel.placement.setCurrentText("Below");panel.margin.setValue(0);assert panel.apply_vertical_placement()==-208
    panel.placement.setCurrentText("Manual Base Z");panel.deck_z.setValue(777);assert panel.apply_vertical_placement()==777


def test_selection_context_preview_stale_generate_and_one_undo(window,app):
    panel=window.workspace.extrusion_panel;window.selection.select("lower");app.processEvents();assert panel.deck_id()=="lower"
    before=deepcopy(window.document.project.physical_world);panel.preview();assert panel.current_proposal and panel.generate_button.isEnabled() and "Ready" in panel.action_state.text()
    panel.custom_height.setValue(192);assert panel.current_proposal is None and not panel.generate_button.isEnabled()
    with pytest.raises(RuntimeError,match="PREVIEW_STALE"):panel.generate()
    panel.preview();count=window.document.undo_stack.count();result=panel.generate();assert result.brush_count>0 and window.document.undo_stack.count()==count+1
    assert window.document.project.semantic_world.get("lower-room").generated_object_ids
    window.document.undo_stack.undo();assert window.document.project.physical_world==before


def test_incomplete_state_explains_next_action(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"empty.ini"),QSettings.Format.IniFormat));window.document.new_project();panel=window.workspace.extrusion_panel
    assert not panel.preview_button.isEnabled() and not panel.generate_button.isEnabled() and panel.action_state.text()=="Select a Deck."
    window.close();app.processEvents()
