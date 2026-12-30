import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.gui.snapping import SnapMode
from dmd.project import DMDProject, PhysicalObject, PhysicalSafetyStatus, PlaneSolidService


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    value = MainWindow(QSettings(str(tmp_path / "m15_4_gate_b.ini"), QSettings.Format.IniFormat))
    project = DMDProject.new("M15.4 Gate B")
    project.physical_world.objects.append(
        PhysicalObject(
            "physical:gate-b",
            "Gate B Brush",
            "BRUSH_GROUP",
            (create_box_brush(0, 0, 0, 64, 64, 64, "textures/common/caulk"),),
            properties={"provenance": "MANUAL_PHYSICAL", "brush_ids": ["brush:gate-b"]},
        )
    )
    value.document.replace_project(project)
    value.workspace.set_workspace("BRUSH")
    view = value.workspace.views["BRUSH"]
    view.set_view_mode("Top")
    value.resize(1000, 700)
    value.show()
    app.processEvents()
    view.resetTransform()
    view.centerOn(32, -32)
    app.processEvents()
    yield value
    value.close()
    app.processEvents()


def _bounds(window):
    brush = window.document.project.physical_world.objects[0].brushes[0]
    report = PlaneSolidService().analyze(brush)
    assert report.status is PhysicalSafetyStatus.SAFE
    return report.metrics.bounds


def _real_modal_drag(window, app, delta, axis=None):
    view = window.workspace.views["BRUSH"]
    center = view.mapFromScene(32, -32)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    app.processEvents()
    assert window.selection.selected_ids
    QTest.keyClick(view, Qt.Key.Key_G)
    if axis:
        QTest.keyClick(view, getattr(Qt.Key, f"Key_{axis}"))
    assert view._keyboard_transform and view._keyboard_transform["operation"] == "MOVE"
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
    app.processEvents()
    assert view._object_drag is not None
    QTest.mouseMove(view.viewport(), center + QPoint(*delta), 20)
    app.processEvents()
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center + QPoint(*delta))
    app.processEvents()


def _enter_spin(spin, text, app):
    editor = spin.lineEdit()
    editor.setFocus()
    editor.selectAll()
    value = str(text).replace(".", spin.locale().decimalPoint())
    QTest.keyClicks(editor, value)
    QTest.keyClick(editor, Qt.Key.Key_Return)
    app.processEvents()


@pytest.mark.parametrize("spacing", [8, 16, 32])
def test_real_brush_g_x_uses_current_grid_and_is_one_undo_transaction(window, app, spacing):
    window.grid.set_value(spacing)
    window.snap.set_enabled(SnapMode.GRID, True)
    before = _bounds(window)
    count = window.document.undo_stack.count()
    _real_modal_drag(window, app, (spacing + 3, 5), "X")
    after = _bounds(window)
    assert after[0] - before[0] == pytest.approx(spacing)
    assert after[1] == pytest.approx(before[1])
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert _bounds(window) == pytest.approx(before)
    window.document.undo_stack.redo()
    assert _bounds(window) == pytest.approx(after)


def test_real_brush_g_free_move_does_not_round_to_grid_when_grid_snap_is_off(window, app):
    window.grid.set_value(32)
    window.snap.set_enabled(SnapMode.GRID, False)
    before = _bounds(window)
    _real_modal_drag(window, app, (13, 7))
    after = _bounds(window)
    assert after[0] - before[0] == pytest.approx(13)
    assert after[1] - before[1] == pytest.approx(-7)


@pytest.mark.parametrize("key", [Qt.Key.Key_R, Qt.Key.Key_S])
def test_real_brush_rotate_scale_escape_is_exact_cancel(window, app, key):
    view = window.workspace.views["BRUSH"]
    window.selection.select("physical:gate-b")
    before = _bounds(window)
    count = window.document.undo_stack.count()
    QTest.keyClick(view, key)
    QTest.keyClick(view, Qt.Key.Key_Escape)
    assert _bounds(window) == pytest.approx(before)
    assert window.document.undo_stack.count() == count


@pytest.mark.parametrize("key", [Qt.Key.Key_R, Qt.Key.Key_S])
def test_real_brush_rotate_scale_enter_commits_safe_geometry_and_undo(window, app, key):
    view = window.workspace.views["BRUSH"]
    window.selection.select("physical:gate-b")
    before = _bounds(window)
    count = window.document.undo_stack.count()
    QTest.keyClick(view, key)
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert PlaneSolidService().analyze(window.document.project.physical_world.objects[0].brushes[0]).status is PhysicalSafetyStatus.SAFE
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert _bounds(window) == pytest.approx(before)


def test_physical_inspector_position_xyz_reaches_authoritative_planes_and_undo(window, app):
    window.selection.select("physical:gate-b")
    inspector = window.inspector
    before = _bounds(window)
    count = window.document.undo_stack.count()
    _enter_spin(inspector.physical_x, before[0] + 24, app)
    after = _bounds(window)
    assert after[0] == pytest.approx(before[0] + 24)
    assert tuple(window.document.project.physical_world.objects[0].brushes[0].planes)
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert _bounds(window) == pytest.approx(before)


@pytest.mark.parametrize(
    "attribute,value",
    [("physical_rotate_x", 30), ("physical_rotate_y", -25), ("physical_rotate_z", 45)],
)
def test_physical_inspector_rotation_deltas_use_safe_transform_command(window, app, attribute, value):
    window.selection.select("physical:gate-b")
    before_planes = tuple(window.document.project.physical_world.objects[0].brushes[0].planes)
    count = window.document.undo_stack.count()
    _enter_spin(getattr(window.inspector, attribute), value, app)
    brush = window.document.project.physical_world.objects[0].brushes[0]
    assert tuple(brush.planes) != before_planes
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert tuple(window.document.project.physical_world.objects[0].brushes[0].planes) == before_planes


def test_physical_inspector_scale_xyz_is_one_safe_undoable_edit(window, app):
    window.selection.select("physical:gate-b")
    before = _bounds(window)
    count = window.document.undo_stack.count()
    _enter_spin(window.inspector.physical_scale_z, 1.5, app)
    after = _bounds(window)
    assert after[5] - after[2] == pytest.approx((before[5] - before[2]) * 1.5)
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert _bounds(window) == pytest.approx(before)
