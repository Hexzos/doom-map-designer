"""Run the deterministic M13.5 editor workflow checkpoint offscreen."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtCore import QSettings

from dmd.gui.application import create_application
from dmd.gui.main_window import MainWindow


ROOT=Path(__file__).resolve().parents[1]


def run():
    app=create_application([])
    with tempfile.TemporaryDirectory(prefix="dmd-m13-") as directory:
        root=Path(directory);project_path=root/"m13 checkpoint.dmd";shutil.copyfile(ROOT/"examples"/"projects"/"dmd_m12_reference.dmd",project_path)
        settings=QSettings(str(root/"settings.ini"),QSettings.Format.IniFormat);window=MainWindow(settings);window.show();app.processEvents();window.open_project(project_path);app.processEvents()
        project=window.document.project;original_ids=[obj.id for obj in project.semantic_world.objects];source_identity=project.sources[0].id;physical_count=len(project.physical_world.objects);obj=project.semantic_world.objects[0];window.selection.select(obj.id);app.processEvents();tree_selected=window.project_panel.item_for_id(obj.id).isSelected();viewport_selected=window.workspace.views["SVG"].items_by_id[obj.id].isSelected();inspector_selected=window.inspector.object.id==obj.id
        window.inspector.name.setText("M13 Checkpoint Room");window.inspector.name.editingFinished.emit();app.processEvents();dirty_after_edit=window.document.dirty;window.document.undo_stack.undo();undo_ok=obj.name!="M13 Checkpoint Room";window.document.undo_stack.redo();redo_ok=obj.name=="M13 Checkpoint Room"
        for grid in (8,4,16):window.grid_combo.setCurrentText(str(grid))
        before_workspace=[item.id for item in project.semantic_world.objects]
        for workspace in ("ASSEMBLY","BRUSH","3D","SVG"):window.workspace.set_workspace(workspace)
        workspace_stable=before_workspace==[item.id for item in project.semantic_world.objects];history_ok=window.document.undo_stack.count()==1;window.save();saved_clean=not window.document.dirty;window.close();app.processEvents()
        reopened=MainWindow(settings);reopened.open_project(project_path);loaded=reopened.document.project
        report={
            "application_launch":"PASS","project_tree":"PASS" if tree_selected else "FAIL",
            "viewport_selection":"PASS" if viewport_selected else "FAIL","inspector_selection":"PASS" if inspector_selected else "FAIL",
            "dirty_after_edit":"PASS" if dirty_after_edit else "FAIL","undo":"PASS" if undo_ok else "FAIL","redo":"PASS" if redo_ok else "FAIL",
            "history":"PASS" if history_ok else "FAIL","grid_sequence":"PASS" if window.grid.value==16 else "FAIL",
            "workspace_stability":"PASS" if workspace_stable else "FAIL","save_clean":"PASS" if saved_clean else "FAIL",
            "reopen_persisted_edit":"PASS" if loaded.semantic_world.get(obj.id).name=="M13 Checkpoint Room" else "FAIL",
            "persistent_ids":"PASS" if [item.id for item in loaded.semantic_world.objects]==original_ids else "FAIL",
            "source_provenance":"PASS" if loaded.sources[0].id==source_identity else "FAIL",
            "physical_world":"PASS" if len(loaded.physical_world.objects)==physical_count else "FAIL",
            "map_generated":False,
        }
        reopened.close();app.processEvents()
    path=ROOT/"examples"/"generated"/"dmd_m13_gui_checkpoint.json";path.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8");return path,report


if __name__=="__main__":
    path,report=run();print(path.relative_to(ROOT));print("PASS" if all(value in ("PASS",False) for value in report.values()) else "FAIL")
