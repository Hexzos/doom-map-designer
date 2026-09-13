import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.main_window import MainWindow
from dmd.gui.commands import MoveVectorObjectCommand
from dmd.project import PhysicalStatus,derive_physical_status

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_3_reference.dmd"
@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])
@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14_3.ini"),QSettings.Format.IniFormat));value.open_project(REFERENCE);yield value;value.close();app.processEvents()


def test_semantic_and_brush_proposal_modes_do_not_commit(window):
    before=len(window.document.project.physical_world.objects);window.workspace.assembly_mode.setCurrentText("Brush Proposal");proposal=window.workspace.views["ASSEMBLY"].brush_proposal
    assert proposal and proposal.proposed_brush_count>0 and len(window.document.project.physical_world.objects)==before and window.workspace.commit_button.isEnabled()


def test_generate_ready_objects_updates_brush_workspace_and_is_undoable(window):
    window.generate_ready_objects();assert len(window.document.project.physical_world.objects)==5
    assert all(derive_physical_status(obj) is PhysicalStatus.CURRENT for obj in window.document.project.semantic_world.objects)
    window.workspace.set_workspace("BRUSH");assert window.workspace.views["BRUSH"].project.physical_world.objects
    window.document.undo_stack.undo();assert not window.document.project.physical_world.objects
    window.document.undo_stack.redo();assert len(window.document.project.physical_world.objects)==5


def test_unlock_edit_preview_and_explicit_rebuild_workflow(window):
    window.generate_ready_objects();window.selection.select("semantic:room-b");window.set_selection_locked(False);obj=window.document.project.semantic_world.get("semantic:room-b");window.document.push(MoveVectorObjectCommand(window.document.project,obj.id,8,0,window.document.notify_content_changed))
    assert derive_physical_status(obj) is PhysicalStatus.PHYSICAL_STALE
    proposal=window.preview_affected_rebuild();assert set(proposal.affected_ids)=={"semantic:room-b","semantic:corridor-a"}
    window.rebuild_affected();assert derive_physical_status(window.document.project.semantic_world.get(obj.id)) is PhysicalStatus.CURRENT


def test_existing_map_exporter_serializes_committed_physical_world(window,tmp_path):
    if not window.document.project.physical_world.objects:window.generate_ready_objects()
    output=Doom3MapExporter().export_project(window.document.project.as_map_project(),tmp_path/"m14_3.map");text=output.read_text(encoding="utf-8")
    assert text.startswith("Version 2") and text.count("brushDef3")==sum(len(item.brushes) for item in window.document.project.physical_world.objects)
