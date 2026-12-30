import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import shutil
import os as operating_system
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.commands import ChangePropertyCommand,RenameObjectCommand
from dmd.gui.documents import DocumentController
from dmd.gui.preferences import EditorPreferences
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project


ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m12_reference.dmd"


@pytest.fixture(scope="module",autouse=True)
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def controller(tmp_path):
    preferences=EditorPreferences(QSettings(str(tmp_path/"settings.ini"),QSettings.Format.IniFormat));return DocumentController(preferences)


def copy_reference(tmp_path,name="project.dmd"):
    path=tmp_path/name;shutil.copyfile(REFERENCE,path);return path


def test_new_open_save_and_save_as_native_workflow(controller,tmp_path):
    created=controller.new_project("New Native Project");assert created.identity.name=="New Native Project" and not controller.dirty
    first=controller.save_as(tmp_path/"new project.dmd");assert first.exists() and first.suffix==".dmd"
    project_id=created.identity.id;second=controller.save_as(tmp_path/"copy folder"/"copy.dmd");assert controller.store.open(second).identity.id==project_id
    opened=controller.open(copy_reference(tmp_path,"opened.dmd"));assert opened.identity.id=="project:m12-reference" and not controller.dirty


def test_dirty_state_tracks_undo_stack_clean_index(controller,tmp_path):
    controller.open(copy_reference(tmp_path));obj=controller.project.semantic_world.objects[0]
    controller.push(RenameObjectCommand(controller.project,obj.id,"Dirty Room",controller.notify_content_changed));assert controller.dirty
    controller.save();assert not controller.dirty
    controller.push(ChangePropertyCommand(controller.project,obj.id,"height",224,controller.notify_content_changed));assert controller.dirty
    controller.undo_stack.undo();assert not controller.dirty
    controller.undo_stack.redo();assert controller.dirty


def test_gui_command_save_reopen_preserves_ids_provenance_physical_and_extensions(controller,tmp_path):
    path=copy_reference(tmp_path,"round trip.dmd");controller.open(path);project=controller.project
    ids=(project.identity.id,[o.id for o in project.semantic_world.objects]);source=serialize_project(project);obj=project.semantic_world.objects[0]
    controller.push(ChangePropertyCommand(project,obj.id,"height",208,controller.notify_content_changed));controller.save();reopened=controller.store.open(path)
    assert reopened.semantic_world.get(obj.id).height==208
    assert (reopened.identity.id,[o.id for o in reopened.semantic_world.objects])==ids
    assert reopened.sources==project.sources and reopened.physical_world==project.physical_world and reopened.extensions==project.extensions
    assert serialize_project(controller.store.open(path))==path.read_text(encoding="utf-8")
    assert source!=path.read_text(encoding="utf-8")


def test_clean_document_does_not_autosave(controller,tmp_path):
    primary=copy_reference(tmp_path);controller.open(primary)
    assert controller.autosave() is None and not controller.recovery_path(primary).exists()


def test_dirty_autosave_is_valid_and_never_overwrites_primary(controller,tmp_path):
    primary=copy_reference(tmp_path);original=primary.read_bytes();controller.open(primary);obj=controller.project.semantic_world.objects[0];controller.push(RenameObjectCommand(controller.project,obj.id,"Recovery Room"))
    recovery=controller.autosave();assert recovery.exists() and recovery!=primary and primary.read_bytes()==original
    recovered=DmdProjectStore().open(recovery);assert recovered.identity.id==controller.project.identity.id and recovered.semantic_world.get(obj.id).name=="Recovery Room"


def test_normal_save_removes_stale_recovery(controller,tmp_path):
    primary=copy_reference(tmp_path);controller.open(primary);obj=controller.project.semantic_world.objects[0];controller.push(RenameObjectCommand(controller.project,obj.id,"Saved Room"));recovery=controller.autosave();assert recovery.exists()
    controller.save();assert not recovery.exists() and not controller.dirty


def test_recovery_can_be_loaded_without_changing_primary_identity(controller,tmp_path):
    primary=copy_reference(tmp_path);controller.open(primary);obj=controller.project.semantic_world.objects[0];controller.push(RenameObjectCommand(controller.project,obj.id,"Recovered Room"));controller.autosave();controller.open(primary,recover=True)
    assert controller.project.semantic_world.get(obj.id).name=="Recovered Room"
    assert controller.project.document_path==str(primary) and controller.project.identity.id=="project:m12-reference"


def test_newer_recovery_is_reported_before_opening_original(controller,tmp_path):
    primary=copy_reference(tmp_path);controller.open(primary);obj=controller.project.semantic_world.objects[0];controller.push(RenameObjectCommand(controller.project,obj.id,"Newer Recovery"));recovery=controller.autosave();future=primary.stat().st_mtime+10;operating_system.utime(recovery,(future,future));found=[];controller.recovery_found.connect(found.append)
    assert controller.open(primary) is None and found==[str(primary)]
    loaded=controller.open_original(primary);assert loaded.semantic_world.get(obj.id).name!="Newer Recovery"


def test_recent_projects_are_preferences_and_missing_paths_are_retained_safely(controller,tmp_path):
    primary=copy_reference(tmp_path);controller.open(primary);missing=tmp_path/"missing.dmd";controller.preferences.add_recent_project(missing)
    assert str(missing) in controller.preferences.recent_projects() and "recent" not in serialize_project(controller.project).lower()


def test_autosave_for_unsaved_project_uses_recovery_area(controller):
    controller.new_project("Unsaved")
    assert controller.recovery_path().name.endswith(".autosave.dmd")


def test_native_workflow_does_not_confuse_open_with_import(controller,tmp_path):
    svg=tmp_path/"source.svg";svg.write_text("<svg/>",encoding="utf-8")
    with pytest.raises(Exception,match="OPEN_REQUIRES_DMD_FILE"):controller.open(svg)
