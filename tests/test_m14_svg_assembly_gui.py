import copy
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.persistence import serialize_project
from dmd.project import AssemblyPreviewService, display_kind


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tests"/"fixtures"/"legacy"/"projects" / "dmd_m14_reference.dmd"


@pytest.fixture(scope="module")
def app(): return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14.ini"),QSettings.Format.IniFormat));value.open_project(REFERENCE);yield value;value.close();app.processEvents()


def test_svg_workspace_renders_semantics_and_unresolved_object(window):
    view=window.workspace.views["SVG"]
    assert window.workspace.current == "SVG" and set(view.items_by_id) == {obj.id for obj in window.document.project.semantic_world.objects}
    unresolved=window.project_panel.item_for_id("semantic:m14-unresolved")
    assert unresolved is not None and unresolved.text(0).startswith("? ")


def test_tree_viewport_and_inspector_selection_synchronize(window,app):
    obj=window.document.project.semantic_world.get("semantic:m14-room");item=window.project_panel.item_for_id(obj.id);item.setSelected(True);app.processEvents()
    assert window.selection.primary_id == obj.id and window.workspace.views["SVG"].items_by_id[obj.id].isSelected()
    assert window.inspector.object.id == obj.id and window.inspector.semantic.currentText() == "ROOM"
    assert window.inspector.deck.currentText() == "deck_ground" and window.inspector.status.text() == "YES"


def test_contextual_reference_inspector_hides_extrusion_controls(window):
    window.selection.select("semantic:m14-reference")
    assert window.inspector.semantic.currentText() == "REFERENCE"
    assert not window.inspector.construction.isEnabled() and not window.inspector.height.isEnabled() and not window.inspector.thickness.isEnabled()


def test_inspector_semantic_deck_construction_and_numeric_edits_are_commands(window):
    window.selection.select("semantic:m14-room");obj=window.inspector.object
    window.inspector.semantic.setCurrentText("CORRIDOR");window.inspector.deck.setCurrentText("deck_upper");window.inspector.construction.setCurrentText("SOLID")
    window.inspector.height.setValue(208);window.inspector.height.editingFinished.emit();window.inspector.thickness.setValue(12);window.inspector.thickness.editingFinished.emit();window.inspector.base_z.setValue(32);window.inspector.base_z.editingFinished.emit()
    assert (display_kind(obj.kind),obj.deck_id,obj.construction,obj.height,obj.thickness,obj.base_z) == ("CORRIDOR","deck_upper","SOLID",208,12,32)
    assert window.document.dirty and window.document.undo_stack.count() == 6
    for _ in range(6):window.document.undo_stack.undo()
    assert (display_kind(obj.kind),obj.deck_id,obj.construction,obj.height,obj.thickness,obj.base_z) == ("ROOM","deck_ground","AUTO",176,16,0)
    for _ in range(6):window.document.undo_stack.redo()
    assert obj.height == 208 and obj.deck_id == "deck_upper"


def test_unresolved_resolution_updates_review_and_problems(window):
    window.selection.select("semantic:m14-unresolved");assert window.inspector.status.text() == "NO" and window.problems.topLevelItemCount() >= 2
    window.inspector.semantic.setCurrentText("ROOM")
    assert window.inspector.status.text() == "YES" and "1 blocked" in window.import_review.summary.text() and window.problems.topLevelItemCount() >= 1
    window.document.undo_stack.undo();assert window.inspector.status.text() == "NO"


def test_multi_edit_uses_one_history_entry(window):
    ids=("semantic:m14-room","semantic:m14-upper");window.selection.set_selection(ids);before=window.document.undo_stack.count();window.inspector.apply_property("height",216)
    assert window.document.undo_stack.count() == before+1 and [window.document.project.semantic_world.get(item).height for item in ids] == [216,216]
    window.document.undo_stack.undo();assert [window.document.project.semantic_world.get(item).height for item in ids] == [176,160]


def test_svg_move_snaps_and_committed_move_is_rejected(window):
    view=window.workspace.views["SVG"];window.selection.select("semantic:m14-room");obj=window.document.project.semantic_world.get("semantic:m14-room");view.move_selected(9,7,window.document);assert obj.footprint[0] == (208,0)
    window.document.undo_stack.undo();assert obj.footprint[0] == (192,0)
    window.selection.select("semantic:m14-committed")
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):view.move_selected(16,0,window.document)


def test_assembly_switch_navigation_and_deck_isolation_are_non_destructive(window):
    project=window.document.project;before_physical=copy.deepcopy(project.physical_world);before_serialized=serialize_project(project);dirty=window.document.dirty;window.workspace.set_workspace("ASSEMBLY");view=window.workspace.views["ASSEMBLY"]
    assert view.preview_scene and len(view.preview_scene.deck_ids) == 3 and project.physical_world == before_physical
    view.navigate(yaw_delta=10,pitch_delta=5);view.isolate_deck("deck_upper")
    assert {volume.deck_id for volume in view.preview_scene.volumes} == {"deck_upper"}
    assert project.physical_world == before_physical and serialize_project(project) == before_serialized and window.document.dirty == dirty
    view.isolate_deck();window.workspace.set_workspace("SVG")


def test_height_thickness_and_base_z_regenerate_preview_without_physical_mutation(window):
    project=window.document.project;obj=project.semantic_world.get("semantic:m14-room");before=copy.deepcopy(project.physical_world);first={item.object_id:item for item in AssemblyPreviewService().build(project).volumes}[obj.id]
    window.selection.select(obj.id);window.inspector.apply_property("height",first.bounds[5]+32);window.inspector.apply_property("thickness",20);window.inspector.apply_property("base_z",48);scene=window.workspace.views["ASSEMBLY"].preview_scene;changed={item.object_id:item for item in scene.volumes}[obj.id]
    assert changed.bounds[2] == 48 and changed.bounds[5] != first.bounds[5] and changed.representation == "HOLLOW_SHELL"
    assert project.physical_world == before


def test_save_reopen_regenerates_equivalent_assembly(window,tmp_path):
    window.selection.select("semantic:m14-room");window.inspector.apply_property("height",204);expected=AssemblyPreviewService().build(window.document.project);path=tmp_path/"M14 GUI round trip.dmd";window.save_as(path);window.open_project(path)
    assert window.workspace.views["ASSEMBLY"].preview_scene.volumes == expected.volumes
