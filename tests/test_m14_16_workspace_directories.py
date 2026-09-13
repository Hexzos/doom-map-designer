from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.preferences import EditorPreferences,PreferencesDialog


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def preferences(tmp_path):
    settings=QSettings(str(tmp_path/"directories.ini"),QSettings.Format.IniFormat)
    value=EditorPreferences(settings);value.set_workspace_root(tmp_path/"DMD Workspace");return value


def test_managed_workspace_creates_predictable_content_directories(tmp_path):
    value=preferences(tmp_path);directories=value.ensure_workspace_directories()
    assert directories=={
        "projects":tmp_path/"DMD Workspace"/"Projects",
        "svg":tmp_path/"DMD Workspace"/"SVG",
        "obj":tmp_path/"DMD Workspace"/"OBJ",
        "maps":tmp_path/"DMD Workspace"/"Maps",
    }
    assert all(path.is_dir() for path in directories.values())


def test_individual_content_directories_can_live_outside_workspace(tmp_path):
    value=preferences(tmp_path);external=tmp_path/"External Assets"/"Vectors";value.set_content_directory("svg",external);directories=value.ensure_workspace_directories()
    assert directories["svg"]==external and external.is_dir()
    assert directories["projects"]==tmp_path/"DMD Workspace"/"Projects"


def test_preferences_dialog_persists_and_creates_custom_directories(app,tmp_path):
    value=preferences(tmp_path);dialog=PreferencesDialog(value);custom=tmp_path/"My Maps";dialog.directories["maps"].setText(str(custom));dialog.accept()
    assert value.content_directory("maps")==custom and custom.is_dir()


def test_file_dialogs_start_in_managed_directories(app,tmp_path,monkeypatch):
    settings=QSettings(str(tmp_path/"window.ini"),QSettings.Format.IniFormat);settings.setValue("paths/workspace_root",str(tmp_path/"DMD"));window=MainWindow(settings);calls=[]
    monkeypatch.setattr("dmd.gui.main_window.QFileDialog.getOpenFileName",lambda *args:(calls.append(args) or ("","")))
    monkeypatch.setattr("dmd.gui.main_window.QFileDialog.getSaveFileName",lambda *args:(calls.append(args) or ("","")))
    window.open_dialog();window.import_svg_dialog();window.save_as_dialog();window.export_map_dialog()
    assert Path(calls[0][2])==tmp_path/"DMD"/"Projects"
    assert Path(calls[1][2])==tmp_path/"DMD"/"SVG"
    assert Path(calls[2][2]).parent==tmp_path/"DMD"/"Projects"
    assert Path(calls[3][2]).parent==tmp_path/"DMD"/"Maps"
    window.close()
