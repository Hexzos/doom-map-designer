import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtCore import QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QCheckBox,QPushButton
import pytest

from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.gui.selection import ComponentRef
from dmd.project import DMDProject,PhysicalObject,PlaneSolidService


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


def physical_project(generated=False,two=True):
    value=DMDProject.new("M15.8.5");first=(create_box_brush(0,0,0,64,64,64),create_box_brush(64,0,0,128,64,64)) if generated else (create_box_brush(0,0,0,64,64,64),)
    value.physical_world.objects.append(PhysicalObject("group:a","Group A","BRUSH_GROUP",first,"semantic:a" if generated else None,properties={"provenance":"GENERATED" if generated else "MANUAL_PHYSICAL","brush_ids":[f"brush:a:{index}" for index in range(len(first))]}))
    if two:value.physical_world.objects.append(PhysicalObject("group:b","Group B","BRUSH_GROUP",(create_box_brush(32,16,0,96,80,64),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:b:0"]}))
    return value


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8-5.ini"),QSettings.Format.IniFormat));value.document.replace_project(physical_project());value.workspace.set_workspace("BRUSH");value.workspace.views["BRUSH"].set_view_mode("Top");value.workspace.brush_mode.setCurrentText("BRUSH");value.resize(1100,750);value.show();app.processEvents();yield value;value.close();app.processEvents()


def test_five_task_tabs_and_profiles_control_absent(window):
    panel=window.tools_panel
    assert [panel.brush_tabs.tabText(i) for i in range(panel.brush_tabs.count())]==["Create","Edit","CSG","Technical"]
    assert not any(widget.text()=="Profiles" for widget in window.workspace.findChildren(QCheckBox))
    assert window.workspace.brush_label_overlay.currentText()=="Labels Off"


def test_draw_brush_is_provisional_until_explicit_accept(window,app):
    view=window.workspace.views["BRUSH"];before=len(window.document.project.physical_world.objects);undo_before=window.document.undo_stack.count()
    assert window.tools_panel.findChild(QPushButton,"drawBrushButton") is not None
    QTest.mouseClick(window.tools_panel.findChild(QPushButton,"drawBrushButton"),Qt.MouseButton.LeftButton)
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(192,192));QTest.mouseMove(view.viewport(),view.mapFromScene(320,288));QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(320,288));app.processEvents()
    assert len(window.document.project.physical_world.objects)==before and window.document.undo_stack.count()==undo_before
    assert view._draw_proposal is not None and view.authoring_tool=="SELECT" and window.tools_panel.accept_draw_brush.isVisible()
    QTest.mouseClick(window.tools_panel.accept_draw_brush,Qt.MouseButton.LeftButton);app.processEvents()
    assert len(window.document.project.physical_world.objects)==before+1 and window.document.undo_stack.count()==undo_before+1
    assert window.document.project.physical_world.objects[-1].name.startswith("Drawn Brush ")


def test_draw_brush_cancel_is_non_destructive(window,app):
    view=window.workspace.views["BRUSH"];before=len(window.document.project.physical_world.objects);undo_before=window.document.undo_stack.count();view.set_authoring_tool("BRUSH",0,128)
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(384,192));QTest.mouseMove(view.viewport(),view.mapFromScene(480,288));QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(480,288));app.processEvents();assert view._draw_proposal is not None
    QTest.keyClick(view,Qt.Key.Key_Escape);app.processEvents();assert view._draw_proposal is None and len(window.document.project.physical_world.objects)==before and window.document.undo_stack.count()==undo_before


def test_manual_brush_semantic_assignment_creates_and_replaces_one_owner(window,app):
    window.document.replace_project(physical_project(two=False));window.selection.select("group:a");before=window.document.undo_stack.count();window.assign_semantic_to_selection("ROOM");app.processEvents();physical=window.document.project.physical_world.objects[0];owner=window.document.project.semantic_world.get(physical.semantic_object_id)
    assert owner.kind=="ROOM" and physical.properties["semantic_kind"]=="ROOM" and window.document.undo_stack.count()==before+1
    owner_id=owner.id;window.assign_semantic_to_selection("CORRIDOR");app.processEvents();physical=window.document.project.physical_world.objects[0];assert physical.semantic_object_id==owner_id and window.document.project.semantic_world.get(owner_id).kind=="CORRIDOR" and len(window.document.project.semantic_world.objects)==1
    window.document.undo_stack.undo();assert window.document.project.semantic_world.get(owner_id).kind=="ROOM";window.document.undo_stack.undo();assert not window.document.project.semantic_world.objects and window.document.project.physical_world.objects[0].semantic_object_id is None


def test_brush_semantic_overlay_is_editor_only_and_toggleable(window,app):
    window.document.replace_project(physical_project(two=False));window.selection.select("group:a");window.assign_semantic_to_selection("ROOM");window.selection.clear();app.processEvents();view=window.workspace.views["BRUSH"];brush_id=window.document.project.physical_world.objects[0].properties["brush_ids"][0];assert view.items_by_id[brush_id].brush().color().name()=="#4caf50"
    window.workspace.brush_semantic_overlay.setChecked(False);app.processEvents();assert view.show_semantic_overlay is False


def test_single_multi_generated_and_locked_transform_explanations(window,app):
    window.tools_panel.brush_tabs.setCurrentIndex(1);window.tools_panel.brush_transform.parentWidget().parentWidget().setChecked(True);window.selection.select("brush:a:0");app.processEvents();assert window.tools_panel.brush_transform.isEnabled() and "1 compatible brush" in window.tools_panel.brush_transform_reason.text()
    window.selection.set_selection(("brush:a:0","brush:b:0"));app.processEvents();assert window.tools_panel.brush_transform.isEnabled() and "2 compatible brushes" in window.tools_panel.brush_transform_reason.text()
    window.document.replace_project(physical_project(generated=True,two=False));window.selection.select("group:a");app.processEvents();assert window.tools_panel.brush_transform.isEnabled() and "2 generated brushes" in window.tools_panel.brush_transform_reason.text()
    window.document.project.physical_world.objects[0].properties["physical_locked"]=True;window.selection.clear();window.selection.select("group:a");app.processEvents();assert not window.tools_panel.brush_transform.isEnabled() and "locked" in window.tools_panel.brush_transform_reason.text().lower()


def test_edit_validator_face_extrude_and_clip_split_modal_context(window,app):
    window.document.replace_project(physical_project(two=False));view=window.workspace.views["BRUSH"];window.workspace.brush_mode.setCurrentText("BRUSH");window.tools_panel.brush_tabs.setCurrentIndex(1);window.selection.select("brush:a:0");app.processEvents();assert window.tools_panel.clip_button.isEnabled() and window.tools_panel.split_button.isEnabled() and not window.tools_panel.extrude_face_button.isEnabled() and not window.tools_panel.clip_context.isVisible()
    QTest.mouseClick(window.tools_panel.clip_button,Qt.MouseButton.LeftButton);app.processEvents();assert view._clip_operation is not None and window.tools_panel.clip_context.isVisible() and window.tools_panel.clipKeepFrontButton.isVisible()
    QTest.keyClick(view,Qt.Key.Key_Escape);app.processEvents();assert view._clip_operation is None and not window.tools_panel.clip_context.isVisible()
    window.selection.select("brush:a:0");QTest.mouseClick(window.tools_panel.split_button,Qt.MouseButton.LeftButton);app.processEvents();assert window.tools_panel.clip_context.isVisible() and not window.tools_panel.clipKeepFrontButton.isVisible();QTest.keyClick(view,Qt.Key.Key_Escape)
    window.workspace.brush_mode.setCurrentText("FACE");component=ComponentRef("group:a","brush:a:0","FACE","face:0",0);window.selection.select_component(component);app.processEvents();assert window.tools_panel.extrude_face_button.isEnabled() and "Face selected" in window.tools_panel.edit_reason.text()


def test_csg_requirements_roles_swap_and_invalid_reason(window,app):
    window.document.replace_project(physical_project());window.workspace.brush_mode.setCurrentText("BRUSH");window.selection.select("brush:a:0");app.processEvents();assert not window.tools_panel.csgIntersectButton.isEnabled() and "exactly two" in window.tools_panel.csg_reason.text()
    window.selection.set_selection(("brush:a:0","brush:b:0"));app.processEvents();assert window.tools_panel.csgIntersectButton.isEnabled() and window.tools_panel.csgUnionButton.isEnabled()
    window.selection.select("brush:a:0");QTest.mouseClick(window.tools_panel.csgTargetButton,Qt.MouseButton.LeftButton);window.selection.select("brush:b:0");QTest.mouseClick(window.tools_panel.csgCutterButton,Qt.MouseButton.LeftButton);assert window.tools_panel.csgSubtractButton.isEnabled();target=window._csg_context.target_id;QTest.mouseClick(window.tools_panel.csgSwapButton,Qt.MouseButton.LeftButton);assert window._csg_context.cutter_id==target


def test_viewport_visibility_and_optional_labels(window,app):
    window.document.replace_project(physical_project(two=False));view=window.workspace.views["BRUSH"];window.workspace.brush_mode.setCurrentText("BRUSH");window.selection.select("brush:a:0");app.processEvents();label=view.labels_by_id["brush:a:0"];assert not label.isVisible()
    window.workspace.brush_label_overlay.setCurrentText("Selected Labels");app.processEvents();assert label.isVisible()
    hide=window.workspace.findChild(QPushButton,"brushHideSelected");QTest.mouseClick(hide,Qt.MouseButton.LeftButton);app.processEvents();assert window.document.project.physical_world.objects[0].properties.get("physical_hidden") is True
    show=window.workspace.findChild(QPushButton,"brushShowAll");QTest.mouseClick(show,Qt.MouseButton.LeftButton);app.processEvents();assert window.document.project.physical_world.objects[0].properties.get("physical_hidden") is False


def test_shell_preserves_safe_convex_provenance(window,app):
    window.document.replace_project(physical_project(two=False));window.workspace.brush_mode.setCurrentText("BRUSH");window.tools_panel.brush_tabs.setCurrentIndex(2);window.tools_panel.shell_button.parentWidget().parentWidget().setChecked(True);window.selection.select("brush:a:0");before=window.document.undo_stack.count();QTest.mouseClick(window.tools_panel.shell_button,Qt.MouseButton.LeftButton);app.processEvents();assert window.document.undo_stack.count()==before+1
    created=window.document.project.physical_world.objects[-1];assert created.properties.get("provenance") and all(PlaneSolidService().analyze(brush).metrics for brush in created.brushes);window.document.undo_stack.undo();window.document.undo_stack.redo()
