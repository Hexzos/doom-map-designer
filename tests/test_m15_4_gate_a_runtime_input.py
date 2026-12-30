import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton

from dmd.gui.main_window import MainWindow


@pytest.fixture(scope="module")
def app(): return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    value = MainWindow(QSettings(str(tmp_path/"m15_4_gate_a.ini"), QSettings.Format.IniFormat)); value.resize(1100, 700); value.show(); app.processEvents(); yield value; value.close(); app.processEvents()


def create_brush_with_real_mouse(window, app):
    window.workspace.set_workspace("BRUSH"); view = window.workspace.views["BRUSH"]; view.set_view_mode("Top"); view.set_authoring_tool("BRUSH", 0, 128); app.processEvents()
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(300, 260)); QTest.mouseMove(view.viewport(), QPoint(380, 340), 20); QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(380, 340)); app.processEvents()
    assert view._draw_proposal is not None and not window.document.project.physical_world.objects
    QTest.keyClick(view,Qt.Key.Key_Return);app.processEvents()
    assert len(window.document.project.physical_world.objects) == 1
    return view, window.document.project.physical_world.objects[0]


def focus_tree_object(window, object_id, app):
    item = window.project_panel.item_for_id(object_id); assert item is not None
    window.project_panel.tree.scrollToItem(item); rect = window.project_panel.tree.visualItemRect(item); QTest.mouseClick(window.project_panel.tree.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center()); app.processEvents(); assert window.selection.selected_ids == (object_id,)


def test_real_mouse_create_tree_select_delete_undo_redo_are_distinct_transactions(window, app):
    view, obj = create_brush_with_real_mouse(window, app); create_count = window.document.undo_stack.count(); focus_tree_object(window, obj.id, app)
    QTest.keyClick(window.project_panel.tree, Qt.Key.Key_Delete); app.processEvents(); assert not window.document.project.physical_world.objects and window.document.undo_stack.count() == create_count+1
    QTest.keyClick(window.project_panel.tree, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); app.processEvents(); assert len(window.document.project.physical_world.objects) == 1
    QTest.keyClick(window.project_panel.tree, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier); app.processEvents(); assert not window.document.project.physical_world.objects
    assert view.scene_model.items() == [] or all(item.data(0) is None for item in view.scene_model.items())


@pytest.mark.parametrize("focus_name", ["tree", "inspector", "tools"])
def test_authoring_shortcuts_route_from_non_text_editor_focus(window, app, focus_name):
    view, obj = create_brush_with_real_mouse(window, app); view.set_authoring_tool("SELECT"); focus_tree_object(window, obj.id, app)
    target = window.project_panel.tree if focus_name=="tree" else window.inspector.advanced_button if focus_name=="inspector" else next((child for child in window.tools_panel.findChildren(QPushButton) if child.isVisible()),None)
    assert target is not None; target.setFocus(); app.processEvents(); QTest.keyClick(target, Qt.Key.Key_G); app.processEvents(); assert view._keyboard_transform and view._keyboard_transform["operation"] == "MOVE"; QTest.keyClick(target, Qt.Key.Key_Escape); assert view._keyboard_transform is None


def test_text_editor_keeps_delete_and_ctrl_z_without_mutating_project(window, app):
    _view, obj = create_brush_with_real_mouse(window, app); focus_tree_object(window, obj.id, app); editor = QLineEdit(window); editor.setText("abc"); editor.show(); editor.setFocus(); editor.setCursorPosition(0); app.processEvents(); count = window.document.undo_stack.count()
    QTest.keyClick(editor, Qt.Key.Key_Delete); assert editor.text()=="bc" and len(window.document.project.physical_world.objects)==1 and window.document.undo_stack.count()==count
    QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); assert editor.text()=="abc" and len(window.document.project.physical_world.objects)==1 and window.document.undo_stack.count()==count; editor.deleteLater()
