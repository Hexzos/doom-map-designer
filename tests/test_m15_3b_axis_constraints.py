import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QUndoStack
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.commands import ExtrudeFaceCommand, ExtrudeSemanticProfileCommand, TransformPhysicalGroupsCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.viewports.physical2d import _axis_delta, _constrained_world_delta, _dominant_axis
from dmd.gui.viewports.spatial_navigation import SpatialView
from dmd.project import DMDProject, PhysicalObject, PhysicalSafetyStatus, PlaneSolidService, SemanticObject


def physical_project():
    project = DMDProject.new("M15.3B Axis")
    obj = PhysicalObject("physical:axis", "Axis Brush", "BRUSH_GROUP", (create_box_brush(0, 0, 0, 32, 64, 96, "textures/common/caulk"),), properties={"provenance": "MANUAL_PHYSICAL", "brush_ids": ["brush:axis"]})
    project.physical_world.objects.append(obj)
    return project, obj


def profile_project(points=((0, 0), (64, 0), (64, 32), (0, 32))):
    project = DMDProject.new("M15.3B Profile Axis")
    semantic = SemanticObject("semantic:axis", "Axis Profile", "SOLID", None, footprint=points, base_z=16, height=128, thickness=16, construction="SOLID", properties={"geometry_closed": True, "material": "textures/common/caulk"})
    project.semantic_world.objects.append(semantic)
    return project, semantic


@pytest.mark.parametrize("axis,expected", [("X", (12, 0, 0)), ("Y", (0, -7, 0)), ("Z", (0, 0, 5))])
def test_world_axis_move_constraint_is_deterministic(axis, expected):
    assert _axis_delta((12, -7, 5), axis) == expected


def test_hidden_view_axis_uses_signed_vertical_displacement():
    assert _constrained_world_delta(SpatialView.TOP, 20, -48, "Z") == (0, 0, 48)
    assert _constrained_world_delta(SpatialView.FRONT, 20, -48, "Y") == (0, 48, 0)


def test_shift_straight_constraint_acquires_dominant_axis_without_overriding_explicit_axis():
    assert _dominant_axis((80, 12, 0)) == "X"
    assert _axis_delta((80, 12, 0), "Y") == (0, 12, 0)


@pytest.mark.parametrize("axis", ["X", "Y", "Z"])
def test_physical_rotation_around_each_world_axis_is_safe_and_undoable(axis):
    project, obj = physical_project(); original = tuple(obj.brushes[0].planes); stack = QUndoStack()
    stack.push(TransformPhysicalGroupsCommand(project, (obj.id,), "ROTATE", (37, axis)))
    assert PlaneSolidService().analyze(obj.brushes[0]).status is PhysicalSafetyStatus.SAFE and tuple(obj.brushes[0].planes) != original
    stack.undo(); assert tuple(obj.brushes[0].planes) == original
    stack.redo(); assert PlaneSolidService().analyze(obj.brushes[0]).status is PhysicalSafetyStatus.SAFE


@pytest.mark.parametrize("axis,scale", [("X", (2, 1, 1)), ("Y", (1, 2, 1)), ("Z", (1, 1, 2))])
def test_physical_axis_scale_changes_only_selected_world_extent(axis, scale):
    project, obj = physical_project(); service = PlaneSolidService(); before = service.analyze(obj.brushes[0]).metrics.bounds
    TransformPhysicalGroupsCommand(project, (obj.id,), "SCALE", scale).redo(); after = service.analyze(obj.brushes[0]).metrics.bounds
    old = (before[3]-before[0], before[4]-before[1], before[5]-before[2]); new = (after[3]-after[0], after[4]-after[1], after[5]-after[2]); index = "XYZ".index(axis)
    assert new[index] == pytest.approx(old[index]*2)
    assert all(new[i] == pytest.approx(old[i]) for i in range(3) if i != index)


@pytest.mark.parametrize("axis,index", [("X", 0), ("Y", 1), ("Z", 2)])
@pytest.mark.parametrize("amount", [128, -128])
def test_signed_profile_extrusion_x_y_z_creates_safe_real_brush(axis, index, amount):
    project, semantic = profile_project(); source = tuple(semantic.footprint); stack = QUndoStack(); command = ExtrudeSemanticProfileCommand(project, semantic.id, amount, axis=axis); stack.push(command)
    report = PlaneSolidService().analyze(command.created.brushes[0]); assert report.status is PhysicalSafetyStatus.SAFE
    bounds = report.metrics.bounds; assert bounds[index+3]-bounds[index] == pytest.approx(abs(amount)); assert command.created.properties["extrusion_axis"] == axis and command.created.properties["extrusion_amount"] == amount
    assert tuple(semantic.footprint) == source; stack.undo(); assert not project.physical_world.objects; stack.redo(); assert project.physical_world.objects


def test_concave_axis_extrusion_decomposes_and_all_parts_pass_safety():
    project, semantic = profile_project(((0,0),(96,0),(96,32),(32,32),(32,96),(0,96))); command = ExtrudeSemanticProfileCommand(project, semantic.id, 64, axis="X"); command.redo()
    assert len(command.created.brushes) == 2 and all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in command.created.brushes)


def test_face_e_defaults_to_normal_and_rejects_incompatible_axis_without_mutation():
    project, obj = physical_project(); stack = QUndoStack(); stack.push(ExtrudeFaceCommand(project, "brush:axis", 3, 32)); assert len(project.physical_world.objects) == 2; stack.undo(); assert len(project.physical_world.objects) == 1
    before = tuple(project.physical_world.objects)
    with pytest.raises(ValueError, match="EXTRUDE_FACE_AXIS_INCOMPATIBLE"): ExtrudeFaceCommand(project, "brush:axis", 3, 32, axis="X")
    assert tuple(project.physical_world.objects) == before


def test_invalid_axis_rejects_without_physical_mutation():
    project, semantic = profile_project()
    with pytest.raises(ValueError, match="EXTRUDE_AXIS_INVALID"): ExtrudeSemanticProfileCommand(project, semantic.id, 64, axis="Q")
    assert not project.physical_world.objects


def test_axis_extrusion_exports_as_brushdef3_map(tmp_path):
    project, semantic = profile_project(); semantic.kind="ROOM"; ExtrudeSemanticProfileCommand(project, semantic.id, -96, axis="Y").redo()
    content = Doom3MapExporter().export_project(project.as_map_project(), tmp_path/"axis_extrusion.map", include_light=False).read_text(encoding="utf-8")
    assert "brushDef3" in content and "textures/common/caulk" in content


def test_modal_axis_feedback_enter_commit_escape_cancel_and_one_undo(tmp_path):
    app = QApplication.instance() or QApplication([]); window = MainWindow(QSettings(str(tmp_path/"axis.ini"), QSettings.Format.IniFormat)); project, semantic = profile_project(); window.document.replace_project(project); view = window.workspace.views["BRUSH"]; view.set_view_mode("Top"); view.set_show_semantic_profiles(True); window.selection.select(semantic.id); window.show(); app.processEvents()
    before = window.document.undo_stack.count(); QTest.keyClick(view, Qt.Key.Key_E); QTest.keyClick(view, Qt.Key.Key_X); assert view._profile_extrude["axis"] == "X"; QTest.keyClick(view, Qt.Key.Key_Escape); assert view._profile_extrude is None and not project.physical_world.objects and window.document.undo_stack.count() == before
    QTest.keyClick(view, Qt.Key.Key_E); QTest.keyClick(view, Qt.Key.Key_Y); QTest.keyClick(view, Qt.Key.Key_Return); assert len(project.physical_world.objects) == 1 and window.document.undo_stack.count() == before+1
    window.document.undo_stack.undo(); assert not project.physical_world.objects; window.document.undo_stack.redo(); assert project.physical_world.objects
    window.selection.select(semantic.id); QTest.keyClick(view, Qt.Key.Key_E); QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton); assert view._profile_extrude is None and len(project.physical_world.objects) == 1
    window.close(); app.processEvents()


def test_brush_g_r_s_axis_keys_set_world_constraint_without_immediate_mutation(tmp_path):
    app = QApplication.instance() or QApplication([]); window = MainWindow(QSettings(str(tmp_path/"brush-axis.ini"), QSettings.Format.IniFormat)); project, obj = physical_project(); window.document.replace_project(project); view = window.workspace.views["BRUSH"]; view.set_view_mode("Top"); window.selection.select(obj.id); original = tuple(obj.brushes[0].planes); window.show(); app.processEvents()
    QTest.keyClick(view, Qt.Key.Key_R); QTest.keyClick(view, Qt.Key.Key_X); assert view._keyboard_transform["axis"] == "X" and view._keyboard_transform["values"] == (15.0, "X"); QTest.keyClick(view, Qt.Key.Key_Escape)
    QTest.keyClick(view, Qt.Key.Key_S); QTest.keyClick(view, Qt.Key.Key_Y); assert view._keyboard_transform["axis"] == "Y" and view._keyboard_transform["values"] == (1.0, 1.1, 1.0); QTest.keyClick(view, Qt.Key.Key_Escape)
    QTest.keyClick(view, Qt.Key.Key_G); QTest.keyClick(view, Qt.Key.Key_Z); assert view._keyboard_transform["axis"] == "Z"; QTest.keyClick(view, Qt.Key.Key_Escape); assert tuple(obj.brushes[0].planes) == original
    window.close(); app.processEvents()


def test_svg_axis_contract_remains_planar(tmp_path):
    app = QApplication.instance() or QApplication([]); window = MainWindow(QSettings(str(tmp_path/"svg-axis.ini"), QSettings.Format.IniFormat)); project, semantic = profile_project(); window.document.replace_project(project); view = window.workspace.views["SVG"]; window.selection.select(semantic.id); window.show(); app.processEvents()
    QTest.keyClick(view, Qt.Key.Key_G); QTest.keyClick(view, Qt.Key.Key_Z); assert view._modal_axis is None; QTest.keyClick(view, Qt.Key.Key_X); assert view._modal_axis == "X"; QTest.keyClick(view, Qt.Key.Key_Escape)
    QTest.keyClick(view, Qt.Key.Key_R); QTest.keyClick(view, Qt.Key.Key_X); assert view._transform["axis"] is None; QTest.keyClick(view, Qt.Key.Key_Z); assert view._transform["axis"] == "Z"; QTest.keyClick(view, Qt.Key.Key_Escape)
    assert semantic.base_z == 16 and not project.physical_world.objects; window.close(); app.processEvents()
