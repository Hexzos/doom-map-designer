import os

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QPoint,QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QPushButton

from dmd.core.deck import Deck
from dmd.gui.main_window import MainWindow
from dmd.gui.viewports import SpatialView,VectorEditMode
from dmd.project import CommitScope,DMDProject,PhysicalCommitService,SemanticObject,dmd_created_properties


def shape(object_id,x0,y0,x1,y1,kind="ROOM"):
    return SemanticObject(object_id,object_id,kind,"deck:ground",footprint=((x0,y0),(x1,y0),(x1,y1),(x0,y1)),height=128,thickness=16,construction="HOLLOW",properties=dmd_created_properties())


def semantic_project():
    value=DMDProject.new("M15.8.1 runtime");value.add_deck(Deck("deck:ground","Ground",1,0));value.semantic_world.objects.extend((shape("moving",0,0,64,64),shape("target",128,0,224,160)));return value


def nongrid_project():
    value=DMDProject.new("Non-grid targets");value.add_deck(Deck("deck:ground","Ground",1,0));value.semantic_world.objects.extend((shape("moving",0,0,16,16),shape("target",37,53,101,149)));return value


def physical_project():
    value=semantic_project();proposal=PhysicalCommitService().propose(value,scope=CommitScope.ALL);PhysicalCommitService().commit(value,proposal);return value


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8-1.ini"),QSettings.Format.IniFormat));value.resize(1100,760);value.show();app.processEvents();yield value;value.close();app.processEvents()


def _drag(view,start,end):
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,start);QTest.mouseMove(view.viewport(),end,20);QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,end)


def _begin_drag(view,start,end):
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,start);QTest.mouseMove(view.viewport(),end,20);QApplication.processEvents()


def test_runtime_object_corner_autosnap_commits_exact_vertex_coincidence(window,app):
    value=semantic_project();window.document.replace_project(value);window.workspace.set_workspace("SVG");view=window.workspace.views["SVG"];window.set_svg_edit_mode("OBJECT");app.processEvents();start=view.mapFromScene(64,0);target=view.mapFromScene(128,0);_drag(view,start,target+QPoint(-2,1));app.processEvents();assert value.semantic_world.get("moving").footprint[1]==value.semantic_world.get("target").footprint[0]==(128,0)


def test_grid_ignores_geometry_vertex_even_if_legacy_autosnap_flag_is_set(window,app):
    value=nongrid_project();window.document.replace_project(value);window.grid.set_value(16);window.snap.set_autosnap_enabled(True);window.workspace.set_workspace("SVG");window.set_svg_edit_mode("OBJECT");view=window.workspace.views["SVG"];app.processEvents();start=view.mapFromScene(16,16);end=view.mapFromScene(37,53);_begin_drag(view,start,end+QPoint(-2,1));preview=tuple(view.items_by_id["moving"].pos().toTuple());QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,end+QPoint(-2,1));app.processEvents();committed=value.semantic_world.get("moving").footprint[2];assert committed==(32,48) and preview==(16.0,32.0) and view.last_snap_diagnostic["winner"] is None


def test_grid_node_drag_ignores_geometry_edge_projection(window,app):
    value=nongrid_project();window.document.replace_project(value);window.grid.set_value(16);window.snap.set_autosnap_enabled(True);window.workspace.set_workspace("SVG");window.selection.select("moving");window.set_svg_edit_mode("NODE");view=window.workspace.views["SVG"];app.processEvents();start=view.mapFromScene(16,16);end=view.mapFromScene(37,96);_drag(view,start,end+QPoint(-2,0));app.processEvents();point=value.semantic_world.get("moving").footprint[2];assert point==(32,96)


def test_grid_resumes_when_no_geometry_target_and_preview_matches_commit(window,app):
    value=nongrid_project();window.document.replace_project(value);window.grid.set_value(16);window.snap.set_autosnap_enabled(True);window.workspace.set_workspace("SVG");window.set_svg_edit_mode("OBJECT");view=window.workspace.views["SVG"];app.processEvents();start=view.mapFromScene(0,0);end=view.mapFromScene(-43,-39);_begin_drag(view,start,end);preview=tuple(view.items_by_id["moving"].pos().toTuple());QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,end);app.processEvents();committed=value.semantic_world.get("moving").footprint[0];assert committed[0]%16==0 and committed[1]%16==0 and committed==preview


def test_runtime_node_to_finite_edge_commits_exact_projected_point(window,app):
    value=semantic_project();window.document.replace_project(value);window.workspace.set_workspace("SVG");window.selection.select("moving");window.set_svg_edit_mode("NODE");view=window.workspace.views["SVG"];app.processEvents();start=view.mapFromScene(64,64);target=view.mapFromScene(128,96);_drag(view,start,target+QPoint(-2,0));app.processEvents();point=value.semantic_world.get("moving").footprint[2];assert point==(128,96) and 0<=point[1]<=160


def test_svg_interaction_mode_is_single_viewport_control_and_actions_share_state(window,app):
    combo=window.workspace.svg_interaction_mode;bar=combo.parent();assert bar.objectName()=="viewportControlBar";assert not any(button.text() in {"Object Mode","Node Mode"} for button in window.tools_panel.findChildren(QPushButton));assert window.workspaceToolbar.findChildren(QPushButton)==[] if hasattr(window,"workspaceToolbar") else True
    combo.setCurrentText("Node");app.processEvents();assert window.workspace.views["SVG"].edit_mode is VectorEditMode.NODE and window.actions["node_mode"].isChecked()
    window.actions["object_mode"].trigger();app.processEvents();assert combo.currentText()=="Object" and window.workspace.views["SVG"].edit_mode is VectorEditMode.OBJECT


@pytest.mark.parametrize("workspace",("ASSEMBLY","BRUSH","3D"))
def test_first_free_entry_frames_non_empty_scene_and_preserves_user_camera(window,app,workspace):
    value=physical_project();window.document.replace_project(value);window.workspace.set_workspace(workspace);view=window.workspace.views[workspace];view.set_view_mode("Free") if hasattr(view,"set_view_mode") else view.set_view("Free");app.processEvents();state=view.navigation.free.state;assert view.navigation.free.framed;center=(112,80,64);assert sum((state.position[i]-center[i])**2 for i in range(3))>0
    before=state.position;view.navigation.move("right",.2);moved=view.navigation.free.state.position;assert moved!=before
    view.set_view_mode("Top") if hasattr(view,"set_view_mode") else view.set_view("Top");view.set_view_mode("Free") if hasattr(view,"set_view_mode") else view.set_view("Free");app.processEvents();assert view.navigation.free.state.position==moved


def test_2_5d_starts_top_and_free_survives_front_and_top(window,app):
    value=physical_project();window.document.replace_project(value);view=window.workspace.views["ASSEMBLY"];assert view.view_mode is SpatialView.TOP and window.workspace.assembly_view.currentText()=="Top";window.workspace.assembly_view.setCurrentText("Free");app.processEvents();assert view.navigation.free.framed;view.navigation.move("forward",.25);saved=view.navigation.free.state.position
    for fixed in ("Front","Top"):
        window.workspace.assembly_view.setCurrentText(fixed);window.workspace.assembly_view.setCurrentText("Free");app.processEvents();assert view.navigation.free.state.position==saved


@pytest.mark.parametrize("span",(64,8192))
def test_free_framing_handles_small_and_large_scenes(window,app,span):
    value=DMDProject.new("Scale");value.add_deck(Deck("deck:ground","Ground",1,0));value.semantic_world.objects.append(shape("scaled",0,0,span,span));PhysicalCommitService().commit(value,PhysicalCommitService().propose(value,scope=CommitScope.ALL));window.document.replace_project(value);view=window.workspace.views["3D"];view.set_view("Free");app.processEvents();assert view.navigation.free.framed and all(abs(component)<1_000_000 for component in view.navigation.free.state.position)


def test_empty_free_scene_is_safe_and_remains_unframed(window,app):
    empty=DMDProject.new("Empty");window.document.replace_project(empty);view=window.workspace.views["3D"];view.set_view("Free");app.processEvents();assert view.view_mode is SpatialView.FREE and not view.navigation.free.framed
