import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication,QPushButton

from dmd.gui.main_window import MainWindow
from dmd.project import BrushEditMode,BrushViewMode,PhysicalEditingService,PhysicalProvenance,physical_provenance

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_3_reference.dmd"
@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])
@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14_4.ini"),QSettings.Format.IniFormat));value.open_project(REFERENCE);value.generate_ready_objects();value.workspace.set_workspace("BRUSH");yield value;value.close();app.processEvents()


def test_physical_view_renders_actual_brushes_and_switches_all_views(window):
    view=window.workspace.views["BRUSH"];assert len(view.items_by_id)==sum(len(item.brushes) for item in window.document.project.physical_world.objects)
    for mode in ("Free","Perspective","Top","Bottom","Front","Back","Left","Right"):window.workspace.brush_view.setCurrentText(mode);assert view.view_mode.value==mode and view.items_by_id
    view.set_wireframe(True);assert view.wireframe


def test_object_face_edge_vertex_modes_are_distinct_from_svg_node_mode(window):
    view=window.workspace.views["BRUSH"]
    for mode in BrushEditMode:window.workspace.brush_mode.setCurrentText(mode.value);assert view.edit_mode is mode and window.selection.mode.value==mode.value


def test_tree_viewport_inspector_share_physical_selection(window):
    ref=PhysicalEditingService().refs(window.document.project)[0];item=window.project_panel.item_for_id(ref.id);assert item is not None;item.setSelected(True);window.project_panel._tree_changed();assert window.selection.primary_id==ref.id
    assert window.inspector.title.text()=="BRUSH" and window.inspector.persistent_id.text()==ref.id and "planes" in window.inspector.brush_status.text()
    assert window.workspace.views["BRUSH"].items_by_id[ref.id].isSelected()


def test_gui_transform_create_duplicate_delete_lock_and_hide(window):
    ref=PhysicalEditingService().refs(window.document.project)[0];window.selection.select(ref.id);window.set_component_unlocked(True,True);window.transform_physical_selection("MOVE",(16,0,0));obj,_=PhysicalEditingService().find(window.document.project,ref.id);assert physical_provenance(obj) is PhysicalProvenance.GENERATED_MODIFIED
    manual=window.create_physical_block((640,320,0,704,384,64));assert physical_provenance(manual) is PhysicalProvenance.MANUAL_PHYSICAL
    duplicate=window.duplicate_physical_selected();assert duplicate.properties["provenance"]=="MANUAL_PHYSICAL";window.set_physical_state("physical_locked",True);assert next(item for item in window.document.project.physical_world.objects if item.id==duplicate.id).properties["physical_locked"]
    window.set_physical_state("physical_locked",False);window.set_physical_state("physical_hidden",True);assert duplicate.properties.get("physical_hidden") or next(item for item in window.document.project.physical_world.objects if item.id==duplicate.id).properties["physical_hidden"]
    window.delete_selected();assert all(item.id!=duplicate.id for item in window.document.project.physical_world.objects);window.document.undo_stack.undo();assert any(item.id==duplicate.id for item in window.document.project.physical_world.objects)


def test_brush_status_bar_reports_mode_grid_count_and_safety(window):
    window._update_workspace_status();text=window.ready_status.text();assert text.startswith("BRUSH |") and "Grid 16" in text and "Brushes" in text and "Safe" in text


def test_m14_12_visual_transform_handles_and_safety_tools(window):
    view=window.workspace.views["BRUSH"];window.workspace.brush_view.setCurrentText("Top");obj=window.document.project.physical_world.objects[0];window.workspace.brush_mode.setCurrentText("GROUP / OBJECT");window.selection.select(obj.id)
    assert {item.data(20) for item in view._transform_items if item.data(20)}=={"nw","n","ne","e","se","s","sw","w","rotate"}
    build=next(action.menu() for action in window.menuBar().actions() if action.text()=="Build");repair=next(action.menu() for action in build.actions() if action.text()=="Repair Selected");assert {"Merge Selected Walls","Cleanup Wall Junctions"}<={action.text() for action in repair.actions()}


def test_m14_12_free_view_never_displays_geometry_transform_handles(window):
    view=window.workspace.views["BRUSH"];window.workspace.brush_view.setCurrentText("Free");window.selection.select(window.document.project.physical_world.objects[0].id)
    assert not view._transform_items
