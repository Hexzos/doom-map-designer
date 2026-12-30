import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.gui.snapping import AutoSnapService, GridService, SnapMode, SnapService
from dmd.project import DMDProject, PhysicalObject, SemanticObject


def shape(object_id, points):
    return SimpleNamespace(id=object_id, footprint=tuple(points))


def mouse_move(x, y):
    return QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(x, y), QPointF(x, y), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)


def mouse_release(x, y):
    return QMouseEvent(QMouseEvent.Type.MouseButtonRelease, QPointF(x, y), QPointF(x, y), Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)


@pytest.mark.parametrize("mode,raw,expected", [
    (SnapMode.VERTEX, (25, 4), "VERTEX_VERTEX"),
    (SnapMode.EDGE, (25, 0), "VERTEX_EDGE"),
    (SnapMode.MIDPOINT, (25, 0), "VERTEX_MIDPOINT"),
])
def test_autosnap_records_each_feature_candidate_and_winner(mode, raw, expected):
    moving=shape("moving",((0,0),(10,0),(10,10),(0,10)));target=shape("target",((37,0),(57,0),(57,20),(37,20)));service=AutoSnapService()
    winner=service.resolve((moving,),(target,),raw,lambda p:p,source_anchor=(10,10),source_id="moving",snap_modes={mode},smart_guides=False)
    trace=service.last_observation
    assert winner and winner.kind==expected and trace["winning_candidate"]["kind"]==expected
    assert trace["raw_translation"]==raw and trace["authored_moving_features"][0]["vertices"]==moving.footprint
    assert trace["generated_snap_candidates"] and "post_snap_correction" in trace


def test_intersection_only_records_cross_object_intersection():
    moving=shape("moving",((0,0),(10,0),(10,10),(0,10)));vertical=shape("vertical",((37,0),(37,20),(39,20),(39,0)));horizontal=shape("horizontal",((30,10),(45,10),(45,12),(30,12)));service=AutoSnapService()
    winner=service.resolve((moving,),(vertical,horizontal),(25,0),lambda p:p,source_anchor=(10,10),source_id="moving",snap_modes={SnapMode.INTERSECTION})
    assert winner and winner.kind=="VERTEX_INTERSECTION" and service.last_observation["winning_candidate"]


def test_smart_guides_only_records_edge_edge_without_geometry_modes():
    moving=shape("moving",((0,0),(10,0),(10,10),(0,10)));target=shape("target",((20,12),(40,12),(40,22),(20,22)));service=AutoSnapService()
    winner=service.resolve((moving,),(target,),(15,0),lambda p:p,source_anchor=None,snap_modes=set(),smart_guides=True)
    assert winner and winner.kind=="EDGE_EDGE" and service.last_observation["smart_guides"]


def test_grid_only_and_geometry_grid_combination_are_observable():
    target=shape("target",((37,64),(53,64),(53,80),(37,80)));service=SnapService(GridService(16));service.enabled={SnapMode.GRID};winner=service.resolve((38,65),(target,),lambda p:p)
    assert winner.mode is SnapMode.GRID and service.last_observation["winning_candidate"]["mode"]=="GRID"
    service.enabled={SnapMode.GRID,SnapMode.VERTEX};winner=service.resolve((38,65),(target,),lambda p:p)
    assert winner.mode is SnapMode.VERTEX and service.last_observation["winning_candidate"]["point"]==(37,64)


@pytest.fixture
def window(tmp_path):
    app=QApplication.instance() or QApplication([]);value=MainWindow(QSettings(str(tmp_path/"m15-9-observation.ini"),QSettings.Format.IniFormat));project=DMDProject.new("M15.9 observation");project.semantic_world.objects.extend((SemanticObject("svg:moving","Moving","REFERENCE",None,footprint=((0,0),(64,0),(64,64),(0,64))),SemanticObject("svg:target","Target","REFERENCE",None,footprint=((137,0),(201,0),(201,64),(137,64)))));project.physical_world.objects.append(PhysicalObject("physical:moving","Brush","BRUSH_GROUP",(create_box_brush(0,0,0,64,64,64),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:moving"]}));value.document.replace_project(project);value.show();app.processEvents();yield value;value.close();app.processEvents()


def test_svg_anchor_observation_proves_interior_grab_fallback(window):
    view=window.workspace.views["SVG"];near=view._grabbed_source_anchor("svg:moving",(1,1));near_trace=dict(view.last_anchor_observation);interior=view._grabbed_source_anchor("svg:moving",(32,32));interior_trace=dict(view.last_anchor_observation)
    assert near==(0,0) and near_trace["authoritative_feature"] and near_trace["anchor_kind"]=="VERTEX"
    assert interior==(32,32) and not interior_trace["authoritative_feature"] and interior_trace["anchor_kind"]=="INTERIOR_GRAB_POINT"


def test_svg_synthetic_drag_observation_has_no_object_relative_saturation(window):
    view=window.workspace.views["SVG"];window.selection.select("svg:moving");view.snap_service.enabled=set();view.snap_service.autosnap_enabled=False;start=QPointF(10,10);view._drag=("OBJECT",start,(0,0),"svg:moving")
    view.mouseMoveEvent(mouse_move(4010,3010));trace=view.last_move_observation
    assert abs(trace["raw_translation"][0])>1000 and abs(trace["raw_translation"][1])>1000 and trace["applied_translation"]==trace["raw_translation"]
    assert trace["preview_geometry"]["svg:moving"][0]==trace["applied_translation"] and trace["winning_candidate"] is None
    view._cancel_interaction_or_clear()


def test_brush_observation_separates_screen_preview_zoom_and_commit_math(window):
    view=window.workspace.views["BRUSH"];view.set_view_mode("Top");window.selection.select("physical:moving");view.scale(2,2);start=QPointF(10,10);view._object_drag=(start,"physical:moving")
    view.mouseMoveEvent(mouse_move(410,210));trace=view.last_move_observation
    assert trace["raw_screen_translation"]==(400,200)
    assert trace["raw_translation"]==trace["applied_translation"]
    assert trace["viewport_size"][0]>0 and trace["generated_snap_candidates"]==()
    view._cancel_modal_transform()


def test_interior_grab_uses_authored_contour_candidates_independent_of_grab_point():
    moving=shape("moving",((0,0),(64,0),(64,64),(0,64)));target=shape("target",((137,0),(201,0),(201,64),(137,64)));service=AutoSnapService()
    first=service.resolve((moving,),(target,),(72,0),lambda p:p,source_anchor=None,source_id="moving",snap_modes={SnapMode.VERTEX});first_trace=dict(service.last_observation)
    second=service.resolve((moving,),(target,),(72,0),lambda p:p,source_anchor=None,source_id="moving",snap_modes={SnapMode.VERTEX});second_trace=dict(service.last_observation)
    assert first and second and first.delta==second.delta==(73,0)
    assert first_trace["source_anchor"] is None and second_trace["winning_candidate"]==first_trace["winning_candidate"]


def test_svg_observation_records_final_committed_geometry(window):
    view=window.workspace.views["SVG"];window.selection.select("svg:moving");view.snap_service.enabled=set();view.snap_service.autosnap_enabled=False;start=view.mapToScene(20,20);view._grabbed_source_anchor("svg:moving",(start.x(),start.y()));view._drag=("OBJECT",start,(start.x(),start.y()),"svg:moving")
    view.mouseMoveEvent(mouse_move(100,80));view.mouseReleaseEvent(mouse_release(100,80));trace=view.last_move_observation
    assert trace["phase"]=="COMMITTED" and trace["final_committed_geometry"] and trace["commit_grid_enabled"] is False


def test_brush_observation_records_grid_source_and_final_geometry(window):
    view=window.workspace.views["BRUSH"];view.set_view_mode("Top");window.selection.select("physical:moving");window.snap.enabled={SnapMode.GRID};start=QPointF(30,30);view._object_drag=(start,"physical:moving")
    view.mouseMoveEvent(mouse_move(83,67));view.mouseReleaseEvent(mouse_release(83,67));trace=view.last_move_observation
    assert trace["phase"]=="COMMITTED" and trace["grid_candidate_source"]["spacing"]==window.grid.value
    assert trace["final_committed_geometry"] and trace["post_snap_correction"]
