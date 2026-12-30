import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtGui import QUndoStack
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.gui.commands import CreateAuthoredPathBrushCommand,CreateBrushAuthoredPathCommand,CreateManualBrushCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.viewports.spatial_navigation import SpatialView
from dmd.persistence.dmd_v1 import deserialize_project,serialize_project
from dmd.project import DMDProject
from dmd.project import PlaneSolidService


def test_brush_authored_polygon_is_persistent_source_not_physical_world():
    project=DMDProject.new("Authored Paths");stack=QUndoStack();before=len(project.physical_world.objects)
    command=CreateBrushAuthoredPathCommand(project,((0,0,0),(16,0,0),(16,16,0)),True,"XY",16,True);stack.push(command)
    item=project.extensions[command.EXTENSION]["items"][0]
    assert item["source_type"]=="BRUSH_AUTHORED_GEOMETRY" and item["working_plane"]=="XY"
    assert item["grid"]=={"enabled":True,"size":16.0} and len(project.physical_world.objects)==before
    loaded=deserialize_project(serialize_project(project));assert loaded.extensions[command.EXTENSION]["items"][0]["id"]==item["id"]
    stack.undo();assert project.extensions[command.EXTENSION]["items"]==[]
    stack.redo();assert project.extensions[command.EXTENSION]["items"][0]["id"]==item["id"]


def test_closed_authored_shape_generates_safe_brushes_in_one_transaction():
    project=DMDProject.new("Closed Shape");source=CreateBrushAuthoredPathCommand(project,((0,0,0),(64,0,0),(64,64,0),(0,64,0)),True,"XY",16,True);stack=QUndoStack();command=CreateAuthoredPathBrushCommand(project,source.record,128);stack.push(command)
    assert len(project.extensions[source.EXTENSION]["items"])==1 and len(project.physical_world.objects)==1
    assert all(PlaneSolidService().analyze(brush).code=="SAFE" for brush in command.created.brushes)
    stack.undo();assert project.extensions[source.EXTENSION]["items"]==[] and project.physical_world.objects==[]
    stack.redo();assert len(project.physical_world.objects)==1


def test_open_authored_path_cannot_generate_physical_brush():
    project=DMDProject.new("Open Path");source=CreateBrushAuthoredPathCommand(project,((0,0,0),(64,0,0),(64,64,0)),False,"XY",16,True)
    with pytest.raises(ValueError,match="MUST_BE_CLOSED"):CreateAuthoredPathBrushCommand(project,source.record,128)


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15_10.ini"),QSettings.Format.IniFormat));value.resize(1000,700);value.show();app.processEvents();yield value;value.close();app.processEvents()


@pytest.mark.parametrize("view,plane",(("Top","XY"),("Bottom","XY"),("Front","XZ"),("Back","XZ"),("Left","YZ"),("Right","YZ")))
def test_brush_authored_path_captures_explicit_orthographic_plane(window,view,plane):
    viewport=window.workspace.views["BRUSH"];window.workspace.set_workspace("BRUSH");viewport.set_view_mode(view)
    assert viewport.begin_authored_path(False);assert viewport._authored_path["plane"]==plane
    viewport.cancel_authored_path()


def test_brush_authored_path_rejects_free_without_mutation(window):
    viewport=window.workspace.views["BRUSH"];viewport.set_view_mode("Free");count=window.document.undo_stack.count();physical=len(window.document.project.physical_world.objects)
    assert not viewport.begin_authored_path(True);assert viewport._authored_path is None
    assert window.document.undo_stack.count()==count and len(window.document.project.physical_world.objects)==physical


def test_brush_authored_path_provisional_accept_is_one_undo_step(window,app):
    viewport=window.workspace.views["BRUSH"];viewport.set_view_mode("Top");window.grid.set_value(16);count=window.document.undo_stack.count();physical=len(window.document.project.physical_world.objects)
    assert viewport.begin_authored_path(True);viewport._authored_path["points"]=[(0.,0.,0.),(16.,0.,0.),(16.,16.,0.)]
    assert viewport.finish_authored_path();assert window.document.undo_stack.count()==count
    QTest.keyClick(viewport,Qt.Key.Key_Return);app.processEvents();assert window.document.undo_stack.count()==count+1
    assert len(window.document.project.physical_world.objects)==physical
    window.document.undo_stack.undo();assert window.document.project.extensions[CreateBrushAuthoredPathCommand.EXTENSION]["items"]==[]


def test_unified_path_closes_on_first_node_and_exposes_brush_generation(window,app):
    window.workspace.set_workspace("BRUSH");app.processEvents();viewport=window.workspace.views["BRUSH"];viewport.set_view_mode("Top");assert viewport.begin_authored_path();viewport._authored_path["points"]=[(0.,0.,0.),(64.,0.,0.),(64.,64.,0.),(0.,64.,0.)]
    first=viewport.mapFromScene(0,0);QTest.mouseClick(viewport.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,first);app.processEvents()
    assert viewport._authored_path["closed"] and viewport._authored_path["provisional"] and window.tools_panel.generate_authored_brush.isVisible()
    count=window.document.undo_stack.count();assert viewport.generate_authored_path_brush();assert window.document.undo_stack.count()==count+1 and window.document.project.physical_world.objects


def test_player_spawn_double_click_places_inside_selected_brush(window,app):
    window.workspace.set_workspace("BRUSH");command=CreateManualBrushCommand(window.document.project,"Spawn Volume",(0,0,0,128,128,128),window.document.notify_content_changed);window.document.push(command);window.selection.select(command.created.id);window.tools_panel.brush_tabs.setCurrentIndex(3);app.processEvents();palette=window.tools_panel.technical_palette;item=next(palette.item(i) for i in range(palette.count()) if palette.item(i).data(Qt.ItemDataRole.UserRole)=="PLAYER_SPAWN");palette.scrollToItem(item);app.processEvents();point=palette.visualItemRect(item).center();count=window.document.undo_stack.count();QTest.mouseClick(palette.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point);QTest.mouseDClick(palette.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point);app.processEvents()
    entities=window.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",());assert len(entities)==1 and tuple(entities[0]["origin"])==(64,64,64);assert window.document.undo_stack.count()==count+1 and entities[0]["id"] in viewport_item_ids(window.workspace.views["BRUSH"])


def viewport_item_ids(view):return set(view.items_by_id)


def test_ctrl_tab_cycles_deterministically_and_reverse(window,app):
    window.workspace.set_workspace("BRUSH");combo=window.workspace.brush_view;combo.setCurrentText("Top")
    QTest.keyClick(window,Qt.Key.Key_Tab,Qt.KeyboardModifier.ControlModifier);app.processEvents();assert combo.currentText()=="Front"
    QTest.keyClick(window,Qt.Key.Key_Tab,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier);app.processEvents();assert combo.currentText()=="Top"


@pytest.mark.parametrize("fov",(30,60,90,120))
def test_fov_setting_reaches_brush_free_and_3d_perspective(window,fov):
    window.workspace.set_perspective_fov(fov)
    brush=window.workspace.views["BRUSH"].navigation
    three_d=window.workspace.views["3D"].navigation
    assert brush.free.state.fov_y==fov and brush.states[SpatialView.PERSPECTIVE].fov_y==fov
    assert three_d.free.state.fov_y==fov and three_d.states[SpatialView.PERSPECTIVE].fov_y==fov
