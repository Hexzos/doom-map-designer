import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.gui.selection import ComponentRef
from dmd.project import DMDProject, PhysicalObject, PhysicalSafetyStatus, PlaneSolidService


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    value = MainWindow(QSettings(str(tmp_path / "gate_c.ini"), QSettings.Format.IniFormat))
    project = DMDProject.new("Gate C")
    project.physical_world.objects.append(
        PhysicalObject(
            "physical:cube",
            "Cube",
            "BRUSH_GROUP",
            (create_box_brush(0, 0, 0, 64, 64, 64, "textures/common/caulk"),),
            properties={"provenance": "MANUAL_PHYSICAL", "brush_ids": ["brush:cube"]},
        )
    )
    value.document.replace_project(project)
    value.workspace.set_workspace("BRUSH")
    view = value.workspace.views["BRUSH"]
    view.set_view_mode("Top")
    value.resize(1000, 700)
    value.show()
    app.processEvents()
    yield value
    value.close()
    app.processEvents()


def _click_scene(view, app, point):
    # World +Y is displayed as scene -Y in the authoritative Top view.
    position = view.mapFromScene(point[0], -point[1])
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, position)
    app.processEvents()
    return position


@pytest.mark.parametrize(
    "mode,point",
    [("FACE", (32, 32)), ("EDGE", (32, 0)), ("VERTEX", (0, 0))],
)
def test_real_viewport_component_picking_uses_selection_service(window, app, mode, point):
    view = window.workspace.views["BRUSH"]
    window.workspace.brush_mode.setCurrentText(mode)
    app.processEvents()
    _click_scene(view, app, point)
    component = window.selection.selected_component
    assert isinstance(component, ComponentRef)
    assert component.brush_id == "brush:cube"
    assert component.physical_object_id == "physical:cube"
    assert component.component_type == mode
    assert component.component_id.lower().startswith(mode.lower() + ":")
    assert view.selected_component == ("brush:cube", component.topology_index)
    assert view._component_items


def test_face_g_z_from_real_pick_mutates_authoritative_planes_and_undo(window, app):
    view = window.workspace.views["BRUSH"]
    window.workspace.brush_mode.setCurrentText("FACE")
    start = _click_scene(view, app, (32, 32))
    before = tuple(window.document.project.physical_world.objects[0].brushes[0].planes)
    count = window.document.undo_stack.count()
    QTest.keyClick(view, Qt.Key.Key_G)
    QTest.keyClick(view, Qt.Key.Key_Z)
    pixels = round(16 * abs(view.transform().m11()))
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    app.processEvents()
    assert view._object_drag is not None
    QTest.mouseMove(view.viewport(), start + QPoint(0, -pixels), 20)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(0, -pixels))
    app.processEvents()
    assert window.document.undo_stack.count() == count + 1, window.ready_status.text()
    brush = window.document.project.physical_world.objects[0].brushes[0]
    assert tuple(brush.planes) != before
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert tuple(window.document.project.physical_world.objects[0].brushes[0].planes) == before


def test_vertex_g_from_real_pick_mutates_authoritative_planes_and_undo(window, app):
    view = window.workspace.views["BRUSH"]
    window.workspace.brush_mode.setCurrentText("VERTEX")
    start = _click_scene(view, app, (0, 0))
    before = tuple(window.document.project.physical_world.objects[0].brushes[0].planes)
    QTest.keyClick(view, Qt.Key.Key_G)
    pixels = round(16 * abs(view.transform().m11()))
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    app.processEvents()
    assert view._object_drag is not None
    QTest.mouseMove(view.viewport(), start + QPoint(-pixels, -pixels), 20)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(-pixels, -pixels))
    app.processEvents()
    brush = window.document.project.physical_world.objects[0].brushes[0]
    assert tuple(brush.planes) != before
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE
    window.document.undo_stack.undo()
    assert tuple(window.document.project.physical_world.objects[0].brushes[0].planes) == before


def test_edge_g_from_real_pick_mutates_authoritative_planes_and_undo(window, app):
    view = window.workspace.views["BRUSH"]
    window.workspace.brush_mode.setCurrentText("EDGE")
    start = _click_scene(view, app, (32, 0))
    before = tuple(window.document.project.physical_world.objects[0].brushes[0].planes)
    QTest.keyClick(view, Qt.Key.Key_G)
    pixels = round(16 * abs(view.transform().m11()))
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(view.viewport(), start + QPoint(0, -pixels), 20)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(0, -pixels))
    app.processEvents()
    brush = window.document.project.physical_world.objects[0].brushes[0]
    assert tuple(brush.planes) != before
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE
    window.document.undo_stack.undo()
    assert tuple(window.document.project.physical_world.objects[0].brushes[0].planes) == before
