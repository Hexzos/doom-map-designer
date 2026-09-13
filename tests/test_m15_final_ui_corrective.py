import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.project import DMDProject, PhysicalObject, PlaneSolidService, SemanticObject


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    value = MainWindow(QSettings(str(tmp_path / "numeric-transform.ini"), QSettings.Format.IniFormat))
    project = DMDProject.new("M15 final UI corrective")
    project.semantic_world.objects.append(SemanticObject("semantic:numeric", "Vector", "REFERENCE", None, footprint=((0, 0), (64, 0), (64, 32), (0, 32))))
    project.physical_world.objects.append(PhysicalObject("physical:numeric", "Brush", "BRUSH_GROUP", (create_box_brush(0, 0, 0, 64, 64, 64),), properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:numeric"]}))
    value.document.replace_project(project)
    value.show();app.processEvents()
    yield value
    value.close();app.processEvents()


def _commit(spin, value, app):
    spin.lineEdit().setFocus();spin.lineEdit().selectAll();text=str(value).replace(".",spin.locale().decimalPoint());QTest.keyClicks(spin.lineEdit(), text);QTest.keyClick(spin.lineEdit(), Qt.Key.Key_Return);app.processEvents()


def _brush_bounds(window):
    return PlaneSolidService().analyze(window.document.project.physical_world.objects[0].brushes[0]).metrics.bounds


def _open_precision(panel):
    panel.parentWidget().parentWidget().setChecked(True)


def test_legacy_fixed_step_primary_controls_are_removed(window):
    labels={button.text() for button in window.tools_panel.findChildren(QPushButton)}
    assert not labels & {"Move +X (Grid)","Move -X (Grid)","Move +Y (Grid)","Move -Y (Grid)","Rotate +15°","Rotate -15°","Scale +10%","Scale -10%"}


def test_svg_arbitrary_numeric_position_rotation_scale_and_undo(window, app):
    window.workspace.set_workspace("SVG");_open_precision(window.tools_panel.svg_transform);window.selection.select("semantic:numeric");app.processEvents()
    count=window.document.undo_stack.count();_commit(window.tools_panel.svg_transform.controls["POSITION:X"].field,37,app)
    points=window.document.project.semantic_world.objects[0].footprint
    assert (min(x for x,_ in points)+max(x for x,_ in points))/2 == pytest.approx(37)
    assert window.document.undo_stack.count()==count+1
    _commit(window.tools_panel.svg_transform.controls["ROTATION:Z"].field,23.5,app)
    assert window.document.project.semantic_world.objects[0].properties["rotation_degrees"]==pytest.approx(23.5)
    _commit(window.tools_panel.svg_transform.controls["SCALE:X"].field,17,app)
    assert window.document.project.semantic_world.objects[0].properties["scale_x"]==pytest.approx(1.17)
    window.document.undo_stack.undo();assert window.document.project.semantic_world.objects[0].properties.get("scale_x",1)==pytest.approx(1)


def test_brush_numeric_position_ignores_grid_and_field_exceeds_slider(window, app):
    window.workspace.set_workspace("BRUSH");window.tools_panel.brush_tabs.setCurrentIndex(1);_open_precision(window.tools_panel.brush_transform);window.selection.select("physical:numeric");window.grid.set_value(16);app.processEvents()
    field=window.tools_panel.brush_transform.controls["POSITION:X"].field;slider=window.tools_panel.brush_transform.controls["POSITION:X"].slider
    count=window.document.undo_stack.count();_commit(field,73,app)
    bounds=_brush_bounds(window);assert (bounds[0]+bounds[3])/2==pytest.approx(73);assert window.document.undo_stack.count()==count+1
    _commit(field,2048,app);bounds=_brush_bounds(window);assert (bounds[0]+bounds[3])/2==pytest.approx(2048)
    assert slider.value()==slider.maximum();assert field.value()==pytest.approx(2048)


def test_invalid_scale_is_rejected_without_project_mutation(window, app):
    window.workspace.set_workspace("BRUSH");window.tools_panel.brush_tabs.setCurrentIndex(1);_open_precision(window.tools_panel.brush_transform);window.selection.select("physical:numeric");before=_brush_bounds(window);count=window.document.undo_stack.count()
    _commit(window.tools_panel.brush_transform.controls["SCALE:X"].field,-100,app)
    assert _brush_bounds(window)==pytest.approx(before);assert window.document.undo_stack.count()==count
    assert "TRANSFORM_INVALID_SCALE" in window.output_panel.toPlainText()


def test_svg_slider_previews_without_mutation_then_commits_one_undo(window, app):
    window.workspace.set_workspace("SVG");_open_precision(window.tools_panel.svg_transform);window.selection.select("semantic:numeric");app.processEvents();row=window.tools_panel.svg_transform.controls["POSITION:X"];obj=window.document.project.semantic_world.objects[0];before=tuple(obj.footprint);count=window.document.undo_stack.count()
    row.slider.setValue(730);row.slider.sliderMoved.emit(730);app.processEvents()
    assert tuple(obj.footprint)==before and not window.workspace.views["SVG"].items_by_id[obj.id].transform().isIdentity()
    row.slider.sliderReleased.emit();app.processEvents()
    assert window.document.undo_stack.count()==count+1 and tuple(obj.footprint)!=before
    window.document.undo_stack.undo();assert tuple(obj.footprint)==before
