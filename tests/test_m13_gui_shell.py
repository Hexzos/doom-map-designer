import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from pathlib import Path

import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtWidgets import QApplication,QDockWidget

from dmd.gui.application import create_application
from dmd.gui.commands import RenameObjectCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.preferences import NavigationProfile,PreferencesDialog
from dmd.gui.workspaces import WORKSPACES
from dmd.persistence import serialize_project


ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m12_reference.dmd"


@pytest.fixture(scope="module")
def app():return create_application([])


@pytest.fixture
def window(app,tmp_path):
    settings=QSettings(str(tmp_path/"gui.ini"),QSettings.Format.IniFormat);value=MainWindow(settings);yield value;value.close();app.processEvents()


def test_application_and_main_window_construct_with_expected_shell(window):
    assert isinstance(window,MainWindow)
    assert set(("Project","Inspector","Problems","Output","History")).issubset(window.docks)
    assert all(isinstance(window.docks[name],QDockWidget) for name in ("Project","Inspector","Problems"))
    assert tuple(window.workspace.views)==WORKSPACES
    assert [action.text() for action in window.menuBar().actions()]==["File","Edit","View","Mode","Build","Help"]


def test_workspace_switching_preserves_project_content_and_ids(window):
    window.open_project(REFERENCE);before=serialize_project(window.document.project);ids=[obj.id for obj in window.document.project.semantic_world.objects]
    for name in WORKSPACES:window.workspace_actions[name].trigger();assert window.workspace.current==name
    assert serialize_project(window.document.project)==before
    assert [obj.id for obj in window.document.project.semantic_world.objects]==ids


def test_layout_state_round_trips_with_versioned_qsettings(app,tmp_path):
    settings=QSettings(str(tmp_path/"layout.ini"),QSettings.Format.IniFormat);first=MainWindow(settings);first.docks["Inspector"].hide();first.preferences.save_layout(first);first.close()
    second=MainWindow(settings);assert second.docks["Inspector"].isHidden();assert int(settings.value("layout/version"))==3;second.close()


def test_m12_reference_opens_without_gui_mutation(window):
    expected=REFERENCE.read_text(encoding="utf-8");window.open_project(REFERENCE)
    assert serialize_project(window.document.project)==expected
    assert window.document.project.identity.id=="project:m12-reference"
    assert len(window.document.project.physical_world.objects)==4


def test_project_tree_reflects_designer_hierarchy(window):
    window.open_project(REFERENCE);tree=window.project_panel.tree
    roots=[tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]
    assert "Sources" in roots and "Decks" in roots
    decks=tree.topLevelItem(roots.index("Decks"));assert any(decks.child(i).text(0).startswith("Deck 1") for i in range(decks.childCount()))
    for obj in window.document.project.semantic_world.objects:assert window.project_panel.item_for_id(obj.id).text(0)==obj.name


def test_tree_selection_updates_viewport_and_inspector(window,app):
    window.open_project(REFERENCE);obj=window.document.project.semantic_world.objects[0];item=window.project_panel.item_for_id(obj.id);item.setSelected(True);app.processEvents()
    assert window.selection.selected_ids==(obj.id,)
    assert window.workspace.views["SVG"].items_by_id[obj.id].isSelected()
    assert window.inspector.object.id==obj.id and window.inspector.name.text()==obj.name


def test_viewport_selection_updates_tree_and_inspector(window,app):
    window.open_project(REFERENCE);obj=window.document.project.semantic_world.objects[1];view=window.workspace.views["SVG"];view.items_by_id[obj.id].setSelected(True);app.processEvents()
    assert window.selection.primary_id==obj.id
    assert window.project_panel.item_for_id(obj.id).isSelected()
    assert window.inspector.object.id==obj.id


def test_multiselection_and_clear_are_synchronized(window,app):
    window.open_project(REFERENCE);ids=[obj.id for obj in window.document.project.semantic_world.objects[:2]];window.selection.set_selection(ids);app.processEvents()
    assert len(window.project_panel.tree.selectedItems())==2 and window.inspector.title.text()=="2 Objects"
    window.selection.clear();app.processEvents();assert not window.project_panel.tree.selectedItems() and window.inspector.title.text()=="No Selection"


def test_inspector_edit_uses_command_history_and_selection_is_not_persisted(window,app):
    window.open_project(REFERENCE);obj=window.document.project.semantic_world.objects[0];window.selection.select(obj.id);before=serialize_project(window.document.project);window.inspector.name.setText("GUI Renamed Room");window.inspector.name.editingFinished.emit();app.processEvents()
    assert obj.name=="GUI Renamed Room" and window.document.undo_stack.count()==1 and window.document.dirty
    assert window.history.stack() is window.document.undo_stack
    window.document.undo_stack.undo();assert obj.name!="GUI Renamed Room" and not window.document.dirty
    window.selection.clear();assert "selection" not in serialize_project(window.document.project).lower()
    assert serialize_project(window.document.project)==before


def test_opengl_foundation_tracks_project_selection_and_picking(window,app):
    window.open_project(REFERENCE);obj=window.document.project.semantic_world.objects[0];view=window.workspace.views["3D"];assert view.project is window.document.project and len(view.camera.position)==3
    view.pick(obj.id);app.processEvents();assert view.highlighted==(obj.id,) and window.selection.primary_id==obj.id


def test_grid_toolbar_exposes_complete_hierarchy_and_status(window):
    assert tuple(int(window.grid_combo.itemText(i)) for i in range(window.grid_combo.count()))==(256,128,64,32,16,8,4,2,1)
    window.grid_combo.setCurrentText("4");assert window.grid.value==4 and "Fine Grid" in window.grid_status.text()
    window.grid_combo.setCurrentText("16");assert window.grid.value==16


def test_problems_output_and_history_panels_are_functional(window):
    window.problems.set_diagnostics([{"severity":"WARNING","object":"Room","object_id":"semantic:x","message":"Review"}]);assert window.problems.topLevelItemCount()==1
    window.output_panel.write("Validation complete");assert "Validation complete" in window.output_panel.toPlainText()
    assert window.history.stack() is window.document.undo_stack


def test_preferences_dialog_updates_application_preferences_only(window):
    before=serialize_project(window.document.project);dialog=PreferencesDialog(window.preferences);dialog.navigation.setCurrentText(NavigationProfile.BLENDER.value);dialog.autosave.setValue(120);dialog.accept()
    assert window.preferences.navigation_profile() is NavigationProfile.BLENDER and window.preferences.autosave_interval()==120
    assert serialize_project(window.document.project)==before
