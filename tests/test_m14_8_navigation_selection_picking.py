import copy
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QPoint,QPointF,QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.picking import LayeredPickingService,PickEntry
from dmd.gui.snapping import GRID_VALUES,GridService,SnapMode,SnapService
from dmd.persistence import serialize_project

ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/"tests/fixtures/legacy/projects/dmd_m14_7_svg_v2_corridor_validation.dmd"


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14_8.ini"),QSettings.Format.IniFormat));value.resize(1100,760);value.show();value.open_project(REFERENCE);app.processEvents();yield value;value.close();app.processEvents()


class WheelEvent:
    def __init__(self,position,delta):self._position=QPointF(position);self._delta=delta;self.accepted=False
    def position(self):return self._position
    def angleDelta(self):return QPoint(0,self._delta)
    def accept(self):self.accepted=True


def identity(point):return point


def test_layered_pick_stack_is_screen_space_stable_and_deterministic():
    entries=(PickEntry("room:b",((0,0),(100,0),(100,100),(0,100)),2),PickEntry("room:a",((0,0),(100,0),(100,100),(0,100)),2),PickEntry("rear",((-10,-10),(110,-10),(110,110),(-10,110)),1))
    service=LayeredPickingService(6);assert [c.object_id for c in service.pick_stack((50,50),entries,identity)]==["room:a","room:b","rear"]
    boundary=service.pick_stack((104,50),(entries[0],),identity);assert boundary[0].hit_kind=="BOUNDARY"
    scaled=lambda point:(point[0]*10,point[1]*10);assert service.pick_stack((1005,500),(entries[0],),scaled) and not service.pick_stack((1007,500),(entries[0],),scaled)


def test_wheel_zoom_is_bounded_cursor_centered_and_presentation_only(window):
    view=window.workspace.views["SVG"];before=serialize_project(window.document.project);physical=copy.deepcopy(window.document.project.physical_world);dirty=window.document.dirty;undo=window.document.undo_stack.count();cursor=QPoint(view.viewport().width()//3,view.viewport().height()//3);anchor=view.mapToScene(cursor)
    event=WheelEvent(cursor,120);view.wheelEvent(event);after=view.mapToScene(cursor);assert event.accepted and after.x()==pytest.approx(anchor.x(),abs=1e-6) and after.y()==pytest.approx(anchor.y(),abs=1e-6)
    for _ in range(100):view.wheelEvent(WheelEvent(cursor,120))
    assert abs(view.transform().m11())<=100
    for _ in range(200):view.wheelEvent(WheelEvent(cursor,-120))
    assert abs(view.transform().m11())>=.02
    view.frame_project();view.frame_selection();assert serialize_project(window.document.project)==before and window.document.project.physical_world==physical and window.document.dirty==dirty and window.document.undo_stack.count()==undo


def test_frame_selection_falls_back_to_all_and_actions_exist(window):
    view=window.workspace.views["SVG"];window.selection.clear();view.resetTransform();view.frame_selection();assert view.transform().m11()!=1
    assert window.actions["frame_project"].text()=="Frame All" and window.actions["frame_project"].shortcut().toString()=="Home" and window.actions["frame_selection"].shortcut().toString()=="F"


def test_select_all_clear_and_locked_committed_objects_remain_selectable(window):
    view=window.workspace.views["SVG"];view.select_all();expected=tuple(obj.id for obj in window.document.project.semantic_world.objects if obj.id in view.items_by_id);assert window.selection.selected_ids==expected
    locked=next(obj for obj in window.document.project.semantic_world.objects if obj.properties.get("authoring_locked") or obj.properties.get("physical_commit_state"));window.selection.select(locked.id);assert view.items_by_id[locked.id].isSelected()
    window.clear_selection();assert not window.selection.selected_ids


def test_shared_boundary_stack_cycles_wraps_and_resets(window):
    view=window.workspace.views["SVG"];objects=window.document.project.semantic_world.objects;pair=None
    for relation in window.document.project.semantic_world.relationships:
        segment=relation.get("shared_segment")
        if relation.get("relationship")=="EXACT" and segment:pair=(relation,segment);break
    assert pair is not None
    relation,segment=pair;mid=((segment[0][0]+segment[1][0])/2,(segment[0][1]+segment[1][1])/2);screen=view.mapFromScene(QPointF(*mid));stack=view.pick_stack(screen);ids=tuple(c.object_id for c in stack);assert relation["source_id"] in ids and relation["target_id"] in ids
    first=view.cycle_under_cursor(screen);second=view.cycle_under_cursor(screen);wrapped=view.cycle_under_cursor(screen);assert first!=second and wrapped==first
    view.reset_pick_cycle();assert view._cycle_ids==() and view._cycle_index==-1


def test_selection_and_navigation_do_not_dirty_or_create_undo(window):
    view=window.workspace.views["SVG"];before=serialize_project(window.document.project);dirty=window.document.dirty;count=window.document.undo_stack.count();view.select_all();window.selection.clear();view.frame_project();assert serialize_project(window.document.project)==before and window.document.dirty==dirty and window.document.undo_stack.count()==count


def test_snap_capability_audit_is_explicit():
    grid=GridService();snap=SnapService(grid);assert tuple(GRID_VALUES)==(256,128,64,32,16,8,4,2,1);assert snap.snap_point(17,-17)==(16,-16)
    snap.set_enabled(SnapMode.VERTEX,True);assert snap.nearest_vertex((9,9),((0,0),(10,10)))==(10,10)
    assert hasattr(snap,"snap_angle") and not hasattr(snap,"nearest_edge") and not hasattr(snap,"nearest_midpoint") and not hasattr(snap,"nearest_intersection")
