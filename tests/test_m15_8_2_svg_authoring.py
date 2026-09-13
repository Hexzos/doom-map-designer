import os

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QPointF,QSettings,Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.world_coordinates import DMD_MIN_SCALE,DMD_WORLD_COORDINATE_LIMIT,normalize_degrees,scale_delta_to_factor
from dmd.gui.main_window import MainWindow
from dmd.gui.primitives import PrimitiveShape,primitive_footprint


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8-2.ini"),QSettings.Format.IniFormat));value.resize(1100,760);value.show();app.processEvents();yield value;value.close();app.processEvents()


def selected_rectangle(window):
    obj=window.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);window.selection.select(obj.id);QApplication.processEvents();return obj


def test_catalog_removes_fake_rounded_rectangle_and_uses_reusable_regular_polygon():
    assert "ROUNDED_RECTANGLE" not in {shape.value for shape in PrimitiveShape};assert PrimitiveShape.DIAMOND in PrimitiveShape
    for sides in (3,4,5,6,8,12):assert len(primitive_footprint(PrimitiveShape.POLYGON,(0,0),(256,256),sides))==sides
    assert primitive_footprint(PrimitiveShape.DIAMOND,(0,0),(100,80))==((50,0),(100,40),(50,80),(0,40))


def test_world_policy_rotation_and_scale_mapping_are_central_and_safe():
    assert DMD_WORLD_COORDINATE_LIMIT==65536 and DMD_MIN_SCALE==.1;assert normalize_degrees(360)==0 and normalize_degrees(450)==90 and normalize_degrees(-90)==270
    assert scale_delta_to_factor(-100)==pytest.approx(.1) and scale_delta_to_factor(0)==1 and scale_delta_to_factor(100)==2


def test_numeric_position_updates_geometry_viewport_and_panel_bidirectionally(window,app):
    obj=selected_rectangle(window);control=window.tools_panel.svg_transform.controls["POSITION:X"];control.committed.emit(512);app.processEvents();bounds=window.workspace.views["SVG"]._selected_bounds();assert bounds.center().x()==pytest.approx(512) and control.field.value()==pytest.approx(512)
    window.workspace.views["SVG"].move_selected(32,-16,window.document,snap_to_grid=False);app.processEvents();assert control.field.value()==pytest.approx(544) and window.tools_panel.svg_transform.controls["POSITION:Y"].field.value()==pytest.approx(112)


def test_numeric_rotation_wraps_and_viewport_rotation_syncs_immediately(window,app):
    obj=selected_rectangle(window);control=window.tools_panel.svg_transform.controls["ROTATION:Z"];control.committed.emit(450);app.processEvents();assert obj.properties["rotation_degrees"]==pytest.approx(90) and control.field.value()==pytest.approx(90)
    view=window.workspace.views["SVG"];pivot=view._selected_bounds().center();view._begin_visual_transform("rotate",pivot+QPointF(100,0));view._preview_visual_transform(pivot+QPointF(0,-100),Qt.KeyboardModifier.AltModifier);view._commit_visual_transform();app.processEvents();assert 0<=obj.properties["rotation_degrees"]<360 and control.field.value()==pytest.approx(obj.properties["rotation_degrees"])


def test_numeric_scale_delta_contract_never_creates_zero_or_negative_geometry(window,app):
    obj=selected_rectangle(window);x=window.tools_panel.svg_transform.controls["SCALE:X"];x.committed.emit(100);app.processEvents();assert obj.properties["scale_x"]==pytest.approx(2) and x.field.value()==pytest.approx(100)
    x.committed.emit(-100);app.processEvents();assert obj.properties["scale_x"]==pytest.approx(.1) and x.field.value()==pytest.approx(-100);assert max(px for px,_ in obj.footprint)-min(px for px,_ in obj.footprint)>0


def test_mirror_is_independent_from_positive_scale_metadata(window,app):
    obj=selected_rectangle(window);before=tuple(obj.footprint);window.mirror_selected("X");app.processEvents();assert tuple(obj.footprint)!=before and obj.properties.get("scale_x",1)==1 and obj.properties["mirror_axis"]=="X"


def test_polyline_click_enter_commits_one_undo_and_escape_is_non_mutating(window,app):
    view=window.workspace.views["SVG"];before=len(window.document.project.semantic_world.objects);count=window.document.undo_stack.count();view.begin_polyline()
    for point in ((0,0),(96,0),(96,96),(0,96)):QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(*point))
    view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress,Qt.Key.Key_Return,Qt.KeyboardModifier.NoModifier));app.processEvents();assert len(window.document.project.semantic_world.objects)==before+1 and window.document.undo_stack.count()==count+1;created=window.document.project.semantic_world.objects[-1];assert created.properties["drawing_tool"]=="POLYLINE"
    window.document.undo_stack.undo();assert len(window.document.project.semantic_world.objects)==before
    view.begin_polyline();QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(0,0));view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress,Qt.Key.Key_Escape,Qt.KeyboardModifier.NoModifier));assert view._polyline_points is None and len(window.document.project.semantic_world.objects)==before


def test_svg_display_modes_are_consolidated(window):
    assert [window.workspace.svg_style_mode.itemText(index) for index in range(window.workspace.svg_style_mode.count())]==["Outline + Tint","Semantic Outline","Source Styling"]


def test_repeated_runtime_drag_frames_always_derive_from_immutable_start(window,app):
    moving=window.create_semantic_shape_at("REFERENCE","RECTANGLE",0,0);target=window.create_semantic_shape_at("REFERENCE","RECTANGLE",512,0);window.selection.select(moving.id);view=window.workspace.views["SVG"];window.set_svg_edit_mode("OBJECT");app.processEvents();source=view.mapFromScene(96,96);intermediate=view.mapFromScene(268,96);destination=view.mapFromScene(352,96)
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=source);QTest.mouseMove(view.viewport(),intermediate,10);QTest.mouseMove(view.viewport(),destination,10);preview=tuple(view.items_by_id[moving.id].pos().toTuple());QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=destination);app.processEvents();committed=moving.footprint[2];assert preview==(256.0,0.0) and committed==(384,128);window.document.undo_stack.undo();assert moving.footprint[2]==(128,128)
