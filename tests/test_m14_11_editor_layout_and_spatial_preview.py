import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.viewports import LabelMode,SpatialView
from dmd.core.deck import Deck
from dmd.project import DMDProject,SemanticObject,dmd_created_properties


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

@pytest.fixture
def window(app,tmp_path):
    settings=QSettings(str(tmp_path/"m14_11.ini"),QSettings.Format.IniFormat);value=MainWindow(settings);yield value;value.close()


def test_contract_layout_uses_project_tools_and_bottom_docks(window):
    assert window.dockWidgetArea(window.docks["Project"])==Qt.DockWidgetArea.LeftDockWidgetArea
    assert window.dockWidgetArea(window.docks["Tools"])==Qt.DockWidgetArea.RightDockWidgetArea
    assert window.dockWidgetArea(window.docks["Inspector"])==Qt.DockWidgetArea.BottomDockWidgetArea

def test_bottom_workflow_tabs_are_stable(window):
    expected={"Materials","Problems","Output","History","Import Review"}
    assert {dock.windowTitle() for dock in window.tabifiedDockWidgets(window.docks["Inspector"])}==expected
    assert all(window.dockWidgetArea(window.docks[name])==Qt.DockWidgetArea.BottomDockWidgetArea for name in ("Inspector",*expected))

def test_tools_are_contextual_and_extrusion_does_not_consume_viewport(window):
    window.workspace.set_workspace("ASSEMBLY");assert window.tools_panel.stack.currentWidget() is window.tools_panel.pages["ASSEMBLY"]
    assert window.workspace.extrusion_panel.parent() is window.tools_panel.pages["ASSEMBLY"]

def test_maximize_and_reset_layout(window):
    window.show();window.toggle_maximize_viewport();assert not window.docks["Project"].isVisible() and not window.docks["Tools"].isVisible()
    window.reset_editor_layout();assert window.docks["Project"].isVisible() and window.docks["Tools"].isVisible()

def test_spatial_views_cover_true_orthographic_sides(window):
    view=window.workspace.views["3D"]
    for mode in SpatialView:view.set_view(mode);assert view.camera.view is mode

def test_camera_navigation_is_editor_state_only(window):
    view=window.workspace.views["3D"];undo=window.document.undo_stack.count();dirty=window.document.dirty;view.navigate(yaw_delta=10,pitch_delta=5,distance_delta=-20);assert window.document.undo_stack.count()==undo and window.document.dirty==dirty

def test_label_default_is_selected_only_and_uuid_is_hidden(window):
    for name in ("ASSEMBLY","3D"):
        view=window.workspace.views[name];assert view.label_mode is LabelMode.SELECTED_ONLY and not view.show_uuids

def test_label_menu_propagates_to_capable_views(window):
    window.set_label_mode(LabelMode.OFF);assert window.workspace.views["SVG"].label_mode=="OFF" and window.workspace.views["ASSEMBLY"].label_mode is LabelMode.OFF

def test_assembly_preview_uses_authoritative_candidate_physical_units(window):
    project=DMDProject.new("M14.11");project.add_deck(Deck("deck:ground","Ground",1,0));project.semantic_world.objects.append(SemanticObject("room:a","Room A","ROOM","deck:ground",footprint=((0,0),(256,0),(256,192),(0,192)),height=128,thickness=16,construction="HOLLOW",properties=dmd_created_properties()));window.workspace.set_project(project)
    view=window.workspace.views["ASSEMBLY"];assert view.brush_proposal is not None
    assert all(unit.physical_object is None or unit.brush_count==len(unit.physical_object.brushes) for unit in view.brush_proposal.units)
