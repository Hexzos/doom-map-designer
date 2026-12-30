import os

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QPoint,QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.deck import Deck
from dmd.gui.main_window import MainWindow
from dmd.gui.snapping import SnapMode
from dmd.project import DMDProject,SemanticObject,dmd_created_properties


def shape(object_id,points):
    return SemanticObject(object_id,object_id,"REFERENCE","deck:ground",footprint=tuple(points),height=0,thickness=0,construction="AUTO",properties=dmd_created_properties())


def project(*objects):
    value=DMDProject.new("Snap architecture");value.add_deck(Deck("deck:ground","Ground",1,0));value.semantic_world.objects.extend(objects);return value


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"snap-architecture.ini"),QSettings.Format.IniFormat));value.resize(1100,760);value.show();app.processEvents();yield value;value.close();app.processEvents()


def configure(window,modes,smart=False):
    window.snap.enabled=set(modes);window.snap.set_autosnap_enabled(smart)


def drag(view,start_world,end_world):
    start=view.mapFromScene(*start_world)+QPoint(-6,4);end=view.mapFromScene(*end_world)+QPoint(-6,4);QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start);QTest.mouseMove(view.viewport(),end,15);QApplication.processEvents();preview=tuple(view.items_by_id[view.selection_service.primary_id].pos().toTuple());QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=end);QApplication.processEvents();return preview


def prepare(window,value,moving="moving"):
    window.document.replace_project(value);window.workspace.set_workspace("SVG");window.set_svg_edit_mode("OBJECT");window.selection.select(moving);QApplication.processEvents();return window.workspace.views["SVG"]


def test_snap_off_free_drag_has_no_hidden_grid_bounds_or_alignment_offset(window):
    moving=shape("moving",((0,0),(20,0),(20,20),(0,20)));view=prepare(window,project(moving));configure(window,(),False);start=view.mapFromScene(20,20)+QPoint(-6,4);end=start+QPoint(31,23);world_start=view.mapToScene(start);world_end=view.mapToScene(end);QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start);QTest.mouseMove(view.viewport(),end,15);preview=tuple(view.items_by_id["moving"].pos().toTuple());QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=end);expected=(world_end.x()-world_start.x(),world_end.y()-world_start.y());assert preview==pytest.approx(expected) and moving.footprint[2]==pytest.approx((20+expected[0],20+expected[1]));assert not view.last_snap_diagnostic["grid_applied"] and view.last_snap_diagnostic["winner"] is None


@pytest.mark.parametrize("legacy_mode",(SnapMode.VERTEX,SnapMode.MIDPOINT,SnapMode.EDGE,SnapMode.INTERSECTION))
def test_runtime_ignores_legacy_geometry_snap_modes(window,legacy_mode):
    moving=shape("moving",((0,0),(16,0),(16,16),(0,16)));target=shape("target",((37,53),(101,53),(101,149),(37,149)));view=prepare(window,project(moving,target));configure(window,(SnapMode.GRID,legacy_mode),True);preview=drag(view,(16,16),(37,53));assert moving.footprint[2]==(32,48) and preview==(16.0,32.0);assert view.last_snap_diagnostic["winner"] is None and view.last_snap_diagnostic["grid_applied"]


def test_smart_guides_flag_cannot_override_grid(window):
    moving=shape("moving",((0,0),(16,0),(16,16),(0,16)));target=shape("target",((37,53),(101,53),(101,149),(37,149)));view=prepare(window,project(moving,target));configure(window,(SnapMode.GRID,),True);preview=drag(view,(16,16),(37,53));assert moving.footprint[2]==(32,48) and preview==(16.0,32.0);assert view.last_snap_diagnostic["grid_applied"] and not view.last_snap_diagnostic["smart_guide_applied"]


def test_grid_only_preview_equals_commit_and_one_drag_is_one_undo(window):
    moving=shape("moving",((0,0),(16,0),(16,16),(0,16)));view=prepare(window,project(moving));configure(window,(SnapMode.GRID,),False);count=window.document.undo_stack.count();preview=drag(view,(16,16),(45,43));assert moving.footprint[2]==(48,48) and preview==(32.0,32.0) and window.document.undo_stack.count()==count+1;window.document.undo_stack.undo();assert moving.footprint[2]==(16,16)


def test_two_consecutive_grid_drags_do_not_reuse_stale_transform(window):
    moving=shape("moving",((0,0),(16,0),(16,16),(0,16)));view=prepare(window,project(moving));configure(window,(SnapMode.GRID,),False)
    first_preview=drag(view,(16,16),(45,43));first=tuple(view.project.semantic_world.get("moving").footprint)
    second_preview=drag(view,(48,48),(77,75));second=tuple(view.project.semantic_world.get("moving").footprint)
    assert first_preview==(32.0,32.0) and first[2]==(48,48)
    assert second_preview==(32.0,32.0) and second[2]==(80,80)


def test_three_drags_are_three_history_transactions(window):
    moving=shape("moving",((0,0),(16,0),(16,16),(0,16)));view=prepare(window,project(moving));configure(window,(SnapMode.GRID,),False);stack=window.document.undo_stack;baseline=stack.count()
    drag(view,(16,16),(45,43));drag(view,(48,48),(77,75));drag(view,(80,80),(109,107))
    assert stack.count()==baseline+3 and view.project.semantic_world.get("moving").footprint[2]==(112,112)
    stack.undo();assert view.project.semantic_world.get("moving").footprint[2]==(80,80)
    stack.undo();assert view.project.semantic_world.get("moving").footprint[2]==(48,48)
    stack.undo();assert view.project.semantic_world.get("moving").footprint[2]==(16,16)
    stack.redo();stack.redo();stack.redo();assert view.project.semantic_world.get("moving").footprint[2]==(112,112)


@pytest.mark.parametrize("factor",(.35,3.0))
def test_grid_node_snap_is_world_space_and_zoom_independent(window,factor):
    moving=shape("moving",((0,0),(64,0),(64,64),(0,64)));view=prepare(window,project(moving));configure(window,(SnapMode.GRID,),False);window.set_svg_edit_mode("NODE");window.selection.select("moving");center=view._content_bounds().center();view.scale(factor,factor);view.centerOn(center);start=view.mapFromScene(64,64);end=view.mapFromScene(100,100);QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start);QTest.mouseMove(view.viewport(),end,15);QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=end);assert moving.footprint[2]==(96,96)
