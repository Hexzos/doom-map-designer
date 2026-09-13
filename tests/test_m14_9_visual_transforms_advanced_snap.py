import copy
import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QPointF,QSettings,Qt
from PySide6.QtWidgets import QApplication,QGraphicsItem

from dmd.gui.main_window import MainWindow
from dmd.gui.snapping import SNAP_TOLERANCE_PX,GridService,SnapMode,SnapService
from dmd.persistence import serialize_project
from dmd.project import effective_authoring_locked

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests/fixtures/legacy/projects/dmd_m14_reference.dmd"


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m14_9.ini"),QSettings.Format.IniFormat));value.resize(1100,620);value.show();value.open_project(REFERENCE);app.processEvents();yield value;value.close();app.processEvents()


def editable(window):return next(obj for obj in window.document.project.semantic_world.objects if obj.id=="semantic:m14-room")


def test_inspector_selection_content_scrolls_without_dock_or_viewport_jump(window,app):
    dock=window.docks["Inspector"];view=window.workspace.views["SVG"];app.processEvents();baseline=(dock.geometry(),view.geometry())
    ids=[obj.id for obj in window.document.project.semantic_world.objects[:3]]
    for selection in (ids[:1],ids[1:2],ids[2:3],ids[:2],(),ids[:1],()):
        window.selection.set_selection(selection);app.processEvents();assert abs(dock.geometry().width()-baseline[0].width())<=2 and abs(view.geometry().width()-baseline[1].width())<=2
    assert window.inspector.scroll.widgetResizable() and window.inspector.scroll.sizeAdjustPolicy().name=="AdjustIgnored" and window.inspector.scroll.verticalScrollBar().maximum()>0


def test_visual_handles_are_screen_space_and_mode_scoped(window):
    view=window.workspace.views["SVG"];obj=editable(window);window.selection.select(obj.id);handles=[item for item in view._transform_items if item.data(10)];assert len(handles)==9 and all(item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations for item in handles)
    sizes=[item.boundingRect().size() for item in handles];view.scale(3,3);view._refresh_transform_handles();assert [item.boundingRect().size() for item in view._transform_items if item.data(10)]==sizes
    view.set_edit_mode("NODE");assert not view._transform_items and view.node_items;view.set_edit_mode("OBJECT")


def test_visual_resize_is_live_single_command_undoable_and_cancelable(window):
    view=window.workspace.views["SVG"];obj=editable(window);window.selection.select(obj.id);old=tuple(obj.footprint);bounds=view._selected_bounds();start=bounds.bottomRight();view._begin_visual_transform("resize:se",start);view._preview_visual_transform(start+QPointF(64,32),Qt.KeyboardModifier.NoModifier);assert view.items_by_id[obj.id].polygon()!=view.items_by_id[obj.id].polygon().__class__([QPointF(*p) for p in old]);count=window.document.undo_stack.count();view._commit_visual_transform();assert tuple(obj.footprint)!=old and obj.properties["scale_x"]!=1 and window.document.undo_stack.count()==count+1;window.document.undo_stack.undo();assert tuple(obj.footprint)==old;window.document.undo_stack.redo();assert tuple(obj.footprint)!=old
    current=tuple(obj.footprint);bounds=view._selected_bounds();view._begin_visual_transform("resize:nw",bounds.topLeft());view._preview_visual_transform(bounds.topLeft()-QPointF(31,31),Qt.KeyboardModifier.NoModifier);view._cancel_interaction_or_clear();assert tuple(obj.footprint)==current


def test_visual_rotation_snaps_exactly_to_45_and_undo_redo(window):
    view=window.workspace.views["SVG"];obj=editable(window);window.selection.select(obj.id);old=tuple(obj.footprint);pivot=view._selected_bounds().center();view._begin_visual_transform("rotate",pivot+QPointF(100,0));view._preview_visual_transform(pivot+QPointF(100,100),Qt.KeyboardModifier.NoModifier);assert view._transform["angle"]==45;count=window.document.undo_stack.count();view._commit_visual_transform();assert obj.properties["rotation_degrees"]==45 and window.document.undo_stack.count()==count+1;window.document.undo_stack.undo();assert tuple(obj.footprint)==old;window.document.undo_stack.redo();assert obj.properties["rotation_degrees"]==45


def test_multi_object_move_is_one_undo_and_preserves_identity(window):
    view=window.workspace.views["SVG"];objects=[obj for obj in window.document.project.semantic_world.objects if not effective_authoring_locked(window.document.project,obj)][:2];ids=[obj.id for obj in objects];old={obj.id:tuple(obj.footprint) for obj in objects};window.selection.set_selection(ids);count=window.document.undo_stack.count();view.move_selected(16,16,window.document,"m14-9-group");assert window.document.undo_stack.count()==count+1 and [obj.id for obj in objects]==ids and all(tuple(obj.footprint)!=old[obj.id] for obj in objects);window.document.undo_stack.undo();assert all(tuple(obj.footprint)==old[obj.id] for obj in objects)


def test_locked_or_committed_participant_blocks_group_policy(window):
    view=window.workspace.views["SVG"];locked=next(obj for obj in window.document.project.semantic_world.objects if effective_authoring_locked(window.document.project,obj));free=editable(window);window.selection.set_selection((free.id,locked.id));before=serialize_project(window.document.project);count=window.document.undo_stack.count();assert not view._selection_editable()
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):view.move_selected(16,16,window.document)
    assert serialize_project(window.document.project)==before and window.document.undo_stack.count()==count


def test_grid_is_the_only_default_snap_mode_and_alt_bypasses_it():
    snap=SnapService(GridService(16));target=SimpleNamespace(id="target",footprint=((0,0),(100,0),(100,100),(0,100)));screen=lambda point:point
    assert snap.enabled=={SnapMode.GRID}
    assert snap.resolve((2,2),(target,),screen).mode is SnapMode.GRID
    assert snap.resolve((51,3),(target,),screen).mode is SnapMode.GRID
    assert snap.resolve((2,2),(target,),screen,bypass=True) is None and SNAP_TOLERANCE_PX==8


def test_segment_intersection_is_finite_and_ranked_deterministically():
    snap=SnapService(GridService(16));a=SimpleNamespace(id="a",footprint=((0,50),(100,50),(100,60),(0,60)));b=SimpleNamespace(id="b",footprint=((50,0),(60,0),(60,100),(50,100)));candidate=snap.resolve((51,51),(a,b),lambda point:point);assert candidate.mode is SnapMode.GRID
    assert snap.segment_intersection(((0,0),(1,0)),((2,-1),(2,1))) is None and snap.segment_intersection(((0,0),(4,4)),((0,4),(4,0)))==(2,2)


def test_snap_marker_is_transient_nonserializing_and_controls_are_exposed(window):
    view=window.workspace.views["SVG"];obj=editable(window);before=serialize_project(window.document.project);candidate=view.snap_service.resolve(obj.footprint[0],window.document.project.semantic_world.objects,view._screen_point,(obj.id,));view._show_snap_marker(candidate);assert view._snap_items and all(item.data(0) is None for item in view._snap_items);view._clear_snap_marker();assert not view._snap_items and serialize_project(window.document.project)==before
    assert set(window.snap_actions)=={SnapMode.GRID} and window.snap_button.menu() is window.snap_menu and not window.snap.autosnap_enabled


def test_node_snap_uses_grid_without_physical_rebuild(window):
    view=window.workspace.views["SVG"];moving=editable(window);physical=copy.deepcopy(window.document.project.physical_world);candidate=view._resolve_snap((19,29),Qt.KeyboardModifier.NoModifier,(moving.id,));assert candidate and candidate.mode is SnapMode.GRID;view.move_vertex(moving.id,0,*candidate.point,window.document);assert moving.footprint[0]==(16,32) and window.document.project.physical_world==physical
