import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtCore import QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QPushButton
import pytest

from dmd.gui.main_window import MainWindow
from dmd.gui.provisional_draw import DrawPhase,ProvisionalDrawController
from dmd.gui.commands import RenameObjectCommand
from dmd.project import BrushAuthoringService,PhysicalCSGService


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-10.ini"),QSettings.Format.IniFormat));value.resize(1100,750);value.show();app.processEvents();yield value;value.close();app.processEvents()


def test_shared_draw_controller_freezes_working_plane_until_clear():
    state=ProvisionalDrawController("BRUSH");state.begin((1,2),"XY");state.update((10,20));state.make_provisional()
    assert state.phase is DrawPhase.PROVISIONAL and state.working_plane=="XY" and state.current==(10.0,20.0)
    with pytest.raises(ValueError,match="ALREADY_ACTIVE"):state.begin((0,0),"XZ")
    state.clear();assert state.phase is DrawPhase.IDLE and state.working_plane is None


def test_svg_draw_is_visible_provisional_cancel_accept_and_undo(window,app):
    window.workspace.set_workspace("SVG");view=window.workspace.views["SVG"];button=window.tools_panel.findChild(QPushButton,"drawShapeButton");assert button is not None and button.isVisible()
    before=len(window.document.project.semantic_world.objects);undo=window.document.undo_stack.count();QTest.mouseClick(button,Qt.MouseButton.LeftButton);QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(32,32));QTest.mouseMove(view.viewport(),view.mapFromScene(160,96));QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(160,96));app.processEvents()
    assert view.draw_state.phase is DrawPhase.PROVISIONAL and len(window.document.project.semantic_world.objects)==before and window.document.undo_stack.count()==undo
    QTest.keyClick(view,Qt.Key.Key_Escape);assert view.draw_state.phase is DrawPhase.IDLE and len(window.document.project.semantic_world.objects)==before
    QTest.mouseClick(button,Qt.MouseButton.LeftButton);QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(32,32));QTest.mouseMove(view.viewport(),view.mapFromScene(160,96));QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(160,96));QTest.keyClick(view,Qt.Key.Key_Return);app.processEvents();obj=window.document.project.semantic_world.objects[-1]
    assert obj.name=="DMD Reference 1" and obj.properties["display_name_origin"]=="AUTO" and window.document.undo_stack.count()==undo+1
    window.document.undo_stack.undo();assert len(window.document.project.semantic_world.objects)==before


def test_draw_brush_v1_refuses_unsupported_plane_and_hollow_has_roles(window,app):
    window.workspace.set_workspace("BRUSH");view=window.workspace.views["BRUSH"];view.set_view_mode("Front");assert view.set_authoring_tool("BRUSH",0,128) is False and view.authoring_tool=="SELECT"
    proposal=BrushAuthoringService().create((0,0),(256,192),0,128,16);shell=PhysicalCSGService().shell(proposal.brushes[0],16)
    assert shell.can_commit and shell.metadata["brush_roles"]==["FLOOR","CEILING","WALL_1","WALL_2","WALL_3","WALL_4"]


def test_semantic_assignment_renames_only_automatic_identity(window,app):
    window.workspace.set_workspace("SVG");automatic=window.create_semantic_shape("REFERENCE");window.selection.select(automatic.id);window.assign_semantic_to_selection("ROOM");app.processEvents();assert automatic.kind=="ROOM" and automatic.name=="DMD Room 1"
    window.document.push(RenameObjectCommand(window.document.project,automatic.id,"Security",window.document.notify_content_changed));window.assign_semantic_to_selection("CORRIDOR");app.processEvents();current=window.document.project.semantic_world.get(automatic.id);assert current.kind=="CORRIDOR" and current.name=="Security"
