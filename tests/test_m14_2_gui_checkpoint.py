import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.project import LocationService,authoring_revision,effective_authoring_locked

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_reference.dmd"

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])
@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14_2.ini"),QSettings.Format.IniFormat));value.open_project(REFERENCE);yield value;value.close();app.processEvents()


def test_lock_unlock_actions_and_stale_status_update_inspector(window):
    obj=window.document.project.semantic_world.get("semantic:m14-room");window.selection.select(obj.id);window.set_selection_locked(True);assert effective_authoring_locked(window.document.project,obj)
    window.set_selection_locked(False);revision=authoring_revision(obj);window.inspector.height.setValue(obj.height+8);window.inspector.height.editingFinished.emit();assert authoring_revision(obj)==revision+1 and "r" in window.inspector.source_state.text()


def test_create_location_action_populates_project_tree(window):
    window.selection.select("semantic:m14-room");window.create_location_from_selection();locations=LocationService().all(window.document.project);assert len(locations)==1 and locations[0].member_object_ids==("semantic:m14-room",)
    roots=[window.project_panel.tree.topLevelItem(i).text(0) for i in range(window.project_panel.tree.topLevelItemCount())];assert "Locations" in roots


def test_brush_and_seal_status_are_visible_without_physical_generation(window):
    window.selection.select("semantic:m14-room");assert "Seal" in window.inspector.brush_status.text() and window.inspector.brush_status.text()!="Not evaluated"
