import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.gui.modal_geometry import ClipOperation, CSGOperandContext, ModalToolState
from dmd.persistence.dmd_v1 import serialize_project
from dmd.project import DMDProject, PhysicalObject, PhysicalSafetyStatus, PlaneSolidService
from dmd.project.physical_authoring import ClipPlane, PhysicalCSGService


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _project(two=False):
    project = DMDProject.new("Gate D")
    project.physical_world.objects.append(PhysicalObject("physical:target", "Target", "BRUSH_GROUP", (create_box_brush(0, 0, 0, 128, 128, 128, "textures/common/caulk"),), properties={"provenance": "MANUAL_PHYSICAL", "brush_ids": ["brush:target"]}))
    if two:
        project.physical_world.objects.append(PhysicalObject("physical:cutter", "Cutter", "BRUSH_GROUP", (create_box_brush(64, 32, 0, 160, 96, 128, "textures/common/caulk"),), properties={"provenance": "MANUAL_PHYSICAL", "brush_ids": ["brush:cutter"]}))
    return project


@pytest.fixture
def window(app, tmp_path):
    value = MainWindow(QSettings(str(tmp_path / "gate_d.ini"), QSettings.Format.IniFormat))
    value.document.replace_project(_project())
    value.workspace.set_workspace("BRUSH")
    value.workspace.views["BRUSH"].set_view_mode("Top")
    value.workspace.brush_mode.setCurrentText("BRUSH")
    value.resize(1000, 700); value.show(); app.processEvents()
    yield value
    value.close(); app.processEvents()


def _bounds(brush):
    report = PlaneSolidService().analyze(brush)
    assert report.status is PhysicalSafetyStatus.SAFE
    return report.metrics.bounds


def test_arbitrary_clip_plane_front_back_both_and_split_share_math():
    brush = create_box_brush(0, 0, 0, 128, 128, 128, "textures/common/caulk")
    plane = ClipPlane((64, -32, 0), (1, 0, 0))
    service = PhysicalCSGService()
    front = service.clip_plane(brush, plane, "KEEP_FRONT")
    back = service.clip_plane(brush, plane, "KEEP_BACK")
    both = service.clip_plane(brush, plane, "KEEP_BOTH")
    split = service.split_plane(brush, plane)
    assert all(value.can_commit for value in (front, back, both, split))
    assert _bounds(front.brushes[0]) == pytest.approx((64, 0, 0, 128, 128, 128))
    assert _bounds(back.brushes[0]) == pytest.approx((0, 0, 0, 64, 128, 128))
    assert tuple(_bounds(item) for item in both.brushes) == tuple(_bounds(item) for item in split.brushes)
    assert all(surface.material == "textures/common/caulk" for item in split.brushes for surface in item.surfaces)


def test_clip_operation_preview_never_mutates_and_cancel_is_exact():
    project = _project(); before = serialize_project(project)
    operation = ClipOperation("brush:target", "TOP")
    operation.add_point((64, -32), project); operation.add_point((64, 160), project)
    assert operation.state is ModalToolState.PREVIEW
    assert operation.front.can_commit and operation.back.can_commit
    assert serialize_project(project) == before
    operation.cancel()
    assert operation.state is ModalToolState.CANCELLED and serialize_project(project) == before


def test_real_clip_ui_keep_front_enter_undo_redo(window, app):
    view = window.workspace.views["BRUSH"]
    window.selection.select("brush:target")
    window.tools_panel.brush_tabs.setCurrentIndex(1)
    button = window.tools_panel.findChild(QPushButton, "clipButton")
    assert button and button.isVisible()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton); app.processEvents()
    assert view._clip_operation.state is ModalToolState.WAITING_POINT_A
    for point in ((64, -32), (64, 160)):
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, view.mapFromScene(*point)); app.processEvents()
    assert view._clip_operation.state is ModalToolState.PREVIEW and len(view._clip_items) >= 4
    assert _bounds(window.document.project.physical_world.objects[0].brushes[0]) == pytest.approx((0, 0, 0, 128, 128, 128))
    count = window.document.undo_stack.count()
    QTest.keyClick(view, Qt.Key.Key_F); QTest.keyClick(view, Qt.Key.Key_Return); app.processEvents()
    assert window.document.undo_stack.count() == count + 1
    committed = _bounds(window.document.project.physical_world.objects[0].brushes[0])
    assert committed == pytest.approx((64, 0, 0, 128, 128, 128), abs=.2)
    window.document.undo_stack.undo(); assert _bounds(window.document.project.physical_world.objects[0].brushes[0]) == pytest.approx((0, 0, 0, 128, 128, 128))
    window.document.undo_stack.redo(); assert _bounds(window.document.project.physical_world.objects[0].brushes[0]) == pytest.approx(committed)


def test_real_split_ui_and_escape_cancel(window, app):
    view = window.workspace.views["BRUSH"]
    window.document.replace_project(_project()); window.workspace.brush_mode.setCurrentText("BRUSH"); window.selection.select("brush:target")
    split = window.tools_panel.findChild(QPushButton, "splitButton")
    QTest.mouseClick(split, Qt.MouseButton.LeftButton); app.processEvents()
    QTest.keyClick(view, Qt.Key.Key_Escape); app.processEvents()
    assert view._clip_operation is None and len(window.document.project.physical_world.objects[0].brushes) == 1
    window.selection.select("brush:target"); QTest.mouseClick(split, Qt.MouseButton.LeftButton)
    for point in ((64, -32), (64, 160)): QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, view.mapFromScene(*point))
    QTest.keyClick(view, Qt.Key.Key_Return); app.processEvents()
    assert len(window.document.project.physical_world.objects[0].brushes) == 2
    assert all(PlaneSolidService().analyze(item).status is PhysicalSafetyStatus.SAFE for item in window.document.project.physical_world.objects[0].brushes)


def test_csg_operands_are_explicit_and_swappable():
    context = CSGOperandContext("brush:target", "brush:cutter")
    context.validate_subtract(); context.swap()
    assert (context.target_id, context.cutter_id) == ("brush:cutter", "brush:target")
    with pytest.raises(ValueError, match="CSG_INCOMPATIBLE_OPERANDS"):
        CSGOperandContext("same", "same").validate_subtract()


def _button(panel, text):
    return next(item for item in panel.findChildren(QPushButton) if item.text() == text)


def test_real_face_pick_e_enter_and_escape_are_modal(window, app):
    view = window.workspace.views["BRUSH"]
    window.document.replace_project(_project()); window.workspace.brush_mode.setCurrentText("FACE")
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, view.mapFromScene(64, -64)); app.processEvents()
    assert window.selection.selected_component.component_type == "FACE"
    count = window.document.undo_stack.count(); QTest.keyClick(view, Qt.Key.Key_E); app.processEvents()
    assert view._profile_extrude and view._profile_extrude["kind"] == "FACE"
    QTest.keyClick(view, Qt.Key.Key_Escape); assert view._profile_extrude is None and window.document.undo_stack.count() == count
    QTest.keyClick(view, Qt.Key.Key_E); QTest.keyClick(view, Qt.Key.Key_Return); app.processEvents()
    assert window.document.undo_stack.count() == count + 1
    assert all(PlaneSolidService().analyze(item).status is PhysicalSafetyStatus.SAFE for obj in window.document.project.physical_world.objects for item in obj.brushes)
    window.document.undo_stack.undo(); assert len(window.document.project.physical_world.objects[0].brushes) == 1


def test_real_csg_controls_set_operands_and_swap_without_selection_order(window, app):
    window.document.replace_project(_project(two=True)); window.workspace.brush_mode.setCurrentText("BRUSH")
    window.tools_panel.brush_tabs.setCurrentIndex(2)
    window.selection.select("brush:target"); QTest.mouseClick(_button(window.tools_panel, "Set Selection as Target"), Qt.MouseButton.LeftButton)
    window.selection.select("brush:cutter"); QTest.mouseClick(_button(window.tools_panel, "Set Selection as Cutter"), Qt.MouseButton.LeftButton)
    assert window._csg_context.target_id == "brush:target" and window._csg_context.cutter_id == "brush:cutter"
    QTest.mouseClick(_button(window.tools_panel, "Swap Target / Cutter"), Qt.MouseButton.LeftButton)
    assert window._csg_context.target_id == "brush:cutter"
    QTest.mouseClick(_button(window.tools_panel, "Swap Target / Cutter"), Qt.MouseButton.LeftButton)
    count = window.document.undo_stack.count(); QTest.mouseClick(_button(window.tools_panel, "Subtract Target − Cutter"), Qt.MouseButton.LeftButton); app.processEvents()
    assert window.document.undo_stack.count() == count + 1
    assert all(PlaneSolidService().analyze(item).status is PhysicalSafetyStatus.SAFE for obj in window.document.project.physical_world.objects for item in obj.brushes)
