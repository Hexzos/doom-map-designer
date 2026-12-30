import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from copy import deepcopy
from math import nan
import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QPushButton
from dmd.core.geometry import Brush,Plane,create_box_brush
from dmd.gui.commands import CreateManualBrushCommand,TransformPhysicalBrushesCommand
from dmd.gui.main_window import MainWindow
from dmd.project import DMDProject,PhysicalObject,PhysicalValidationService,TechnicalEntityService
from dmd.project.validation_report import project_validation_revision

def project():
    value=DMDProject.new("Gate L");value.physical_world.objects.append(PhysicalObject("physical:l","Valid", "MANUAL_BLOCK",(create_box_brush(0,0,0,128,128,128),),properties={"brush_ids":["brush:l"],"provenance":"MANUAL_PHYSICAL"}));TechnicalEntityService().all(value).append(TechnicalEntityService().point_light(value,(300,300,64),(16,16,16)));return value

def test_structured_selection_and_world_reports_are_nondestructive():
    value=project();before=deepcopy(value);service=PhysicalValidationService();selection=service.validate_selection(value,("brush:l",));assert selection.valid and selection.scope=="SELECTION" and {item.code for item in selection.checks}>={"FINITE","CONVEX","VALID_PLANES","NONZERO_VOLUME","EXPORTABLE"};world=service.validate_world(value);assert world.valid and any(item.code=="TECHNICAL_VALID" for item in world.checks);assert value==before

def test_invalid_controlled_fixture_reports_stable_owner_without_mutation():
    value=project();invalid=Brush([Plane(nan,0,0,0),Plane(0,1,0,0),Plane(0,0,1,0),Plane(-1,0,0,-1)],"_emptyname");value.physical_world.objects.append(PhysicalObject("physical:invalid","Invalid","MANUAL_BLOCK",(invalid,),properties={"brush_ids":["brush:invalid"]}));before=project_validation_revision(value);report=PhysicalValidationService().validate_selection(value,("physical:invalid",));assert not report.valid and any(item.object_id=="physical:invalid" and item.severity in {"ERROR","FATAL"} for item in report.diagnostics);assert project_validation_revision(value)==before

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])
@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"gate_l.ini"),QSettings.Format.IniFormat));value.document.project=project();value.document.project_changed.emit(value.document.project);value.workspace.set_workspace("BRUSH");view=value.workspace.views["BRUSH"];view.set_view_mode("Top");value.show();app.processEvents();yield value;value.close();app.processEvents()

def test_real_viewport_validate_selection_is_zero_undo_and_problem_integrated(window,app):
    view=window.workspace.views["BRUSH"];window.workspace.brush_mode.setCurrentText("BRUSH");QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,view.mapFromScene(16,-16));app.processEvents();assert window.selection.primary_id=="brush:l";before=deepcopy(window.document.project);count=window.document.undo_stack.count();window._run_brush_tool("validate_selection");app.processEvents();assert window._validation_report.valid and window.document.project==before and window.document.undo_stack.count()==count and "exportable" in window.ready_status.text()

def test_validate_world_includes_technical_and_report_becomes_stale(window,app):
    count=window.document.undo_stack.count();window._run_brush_tool("validate_physical_world");report=window._validation_report;assert any(item.code=="TECHNICAL_VALID" for item in report.checks) and window.document.undo_stack.count()==count
    window.document.push(TransformPhysicalBrushesCommand(window.document.project,("brush:l",),"MOVE",(16,0,0),window.document.notify_content_changed));app.processEvents();assert report.stale(window.document.project) and "stale" in window.ready_status.text()

def test_visibility_and_repair_are_separate_and_repair_is_undoable(window):
    labels=[window.tools_panel.brush_tabs.tabText(i) for i in range(window.tools_panel.brush_tabs.count())];assert labels==["Create","Edit","CSG","Technical"];assert window.workspace.findChild(QPushButton,"brushHideSelected") and window.workspace.findChild(QPushButton,"brushShowAll") and window.workspace.findChild(QPushButton,"brushValidateSelection") is None
    command=CreateManualBrushCommand(window.document.project,"Repair Operand",(144,0,0,272,128,128),window.document.notify_content_changed,"physical:repair");window.document.push(command);before=deepcopy(window.document.project.physical_world);count=window.document.undo_stack.count();window.selection.select("brush:l");window.document.push(TransformPhysicalBrushesCommand(window.document.project,("brush:l",),"MOVE",(0,16,0),window.document.notify_content_changed));assert window.document.undo_stack.count()==count+1 and window.document.project.physical_world!=before;window.document.undo_stack.undo();assert window.document.project.physical_world==before
