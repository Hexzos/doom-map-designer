from copy import deepcopy
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtGui import QUndoStack
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.geometry import create_box_brush
from dmd.gui.commands import ExtrudeSemanticProfileCommand,RadiusCornerCommand,RadiusPhysicalEdgeCommand
from dmd.gui.selection import ComponentRef
from dmd.project import DMDProject,PhysicalObject,PlaneSolidService,SVGCornerRadiusService,BrushCornerRadiusService
from dmd.project.model import SemanticObject
from dmd.gui.main_window import MainWindow
from dmd.persistence.dmd_v1 import deserialize_project,serialize_project

def semantic():
    return SemanticObject("semantic:h","Gate H","REFERENCE",None,None,None,((0,0),(128,0),(128,128),(0,128)),0,0,0,"AUTO",properties={"geometry_closed":True,"semantic_resolved":False})

def project():
    value=DMDProject.new("Gate H");value.semantic_world.objects.append(semantic());brush=create_box_brush(0,0,0,128,128,128,"textures/common/caulk");value.physical_world.objects.append(PhysicalObject("physical:h","Gate H Box","MANUAL_BLOCK",(brush,),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:h:0"],"brush_roles":["MANUAL"]}));return value

def test_svg_true_radius_single_node_clamps_and_reports_effective_radius():
    obj=semantic();candidate=SVGCornerRadiusService().propose(obj,(0,),13,4);assert candidate.radius==13 and len(candidate.footprint)==8
    assert candidate.footprint[0]==pytest.approx((0,13));assert candidate.footprint[4]==pytest.approx((13,0))
    clamped=SVGCornerRadiusService().propose(obj,(0,),129,None,16);assert clamped.radius==pytest.approx(112) and 2<=clamped.segments<=32
    with pytest.raises(ValueError,match="REQUIRES_ONE_SELECTED_NODE"):SVGCornerRadiusService().propose(obj,(0,2),13,4)

def test_svg_zero_radius_preserves_sharp_authored_geometry():
    obj=semantic();candidate=SVGCornerRadiusService().propose(obj,(0,),0,4);assert candidate.radius==0 and candidate.footprint==obj.footprint

def test_svg_command_one_exact_undo_and_semantic_identity():
    value=project();obj=value.semantic_world.get("semantic:h");before=deepcopy(obj);stack=QUndoStack();stack.push(RadiusCornerCommand(value,obj.id,(0,),16,segments=4,grid_size=8));assert len(obj.footprint)==8 and obj.kind==before.kind and stack.count()==1 and obj.properties["corner_radius_grid_size"]==8
    rounded=deepcopy(obj.footprint);stack.undo();assert obj.footprint==before.footprint and obj.properties==before.properties;stack.redo();assert obj.footprint==rounded

@pytest.mark.parametrize("axis",(0,1,2))
def test_brush_axis_edges_are_safe(axis):
    brush=create_box_brush(0,0,0,128,128,128,"textures/common/caulk");metrics=PlaneSolidService().analyze(brush).metrics
    edge=next(i for i,(a,b) in enumerate(metrics.edges) if abs(metrics.vertices[a][axis]-metrics.vertices[b][axis])>1)
    proposal=BrushCornerRadiusService().propose(brush,edge,32,4);assert proposal.can_commit;assert len(proposal.brushes[0].planes)==9;assert PlaneSolidService().analyze(proposal.brushes[0]).code=="SAFE"

def test_brush_segments_material_and_command_exact_undo():
    value=project();obj=value.physical_world.objects[0];brush=obj.brushes[0];edge=0;proposal=BrushCornerRadiusService().propose(brush,edge,32,8);assert proposal.can_commit and len(proposal.brushes[0].planes)==13 and all(s.material=="textures/common/caulk" for s in proposal.brushes[0].surfaces)
    ref=ComponentRef(obj.id,"brush:h:0","EDGE","edge:test",edge);stack=QUndoStack();before=deepcopy(obj);stack.push(RadiusPhysicalEdgeCommand(value,ref,32,4));assert stack.count()==1 and obj.properties["physical_last_operation"]=="CORNER_RADIUS";rounded=deepcopy(obj.brushes);stack.undo();assert obj.brushes==before.brushes and obj.properties==before.properties;stack.redo();assert obj.brushes==rounded

def test_brush_invalid_is_atomic():
    value=project();obj=value.physical_world.objects[0];before=deepcopy(obj)
    ref=ComponentRef(obj.id,"brush:h:0","EDGE","edge:test",0)
    with pytest.raises(ValueError,match="CORNER_RADIUS_TOO_LARGE"):RadiusPhysicalEdgeCommand(value,ref,200,4)
    assert obj==before

def test_svg_and_brush_round_trip():
    value=project();stack=QUndoStack();stack.push(RadiusCornerCommand(value,"semantic:h",(0,),16,segments=4));obj=value.physical_world.objects[0];stack.push(RadiusPhysicalEdgeCommand(value,ComponentRef(obj.id,"brush:h:0","EDGE","edge:test",0),24,4));loaded=deserialize_project(serialize_project(value));assert loaded.semantic_world.get("semantic:h").footprint==value.semantic_world.get("semantic:h").footprint;assert loaded.physical_world.objects[0].brushes==value.physical_world.objects[0].brushes;assert loaded.physical_world.objects[0].properties["corner_radius"]["radius"]==24

def test_rounded_svg_remains_compatible_with_physical_generation():
    value=project();stack=QUndoStack();stack.push(RadiusCornerCommand(value,"semantic:h",(0,),16,segments=4));command=ExtrudeSemanticProfileCommand(value,"semantic:h",128);stack.push(command);assert command.created.brushes and all(PlaneSolidService().analyze(brush).code=="SAFE" for brush in command.created.brushes)

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"gate_h.ini"),QSettings.Format.IniFormat));value.resize(1000,700);value.show();app.processEvents();yield value;value.close();app.processEvents()

def test_svg_real_node_modal_preview_confirm_cancel(window,app):
    obj=window.create_semantic_shape("REFERENCE");view=window.workspace.views["SVG"];window.workspace.set_workspace("SVG");window.selection.select(obj.id);window.set_svg_edit_mode("NODE");app.processEvents();item=view.node_items[(obj.id,0)];QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,view.mapFromScene(item.scenePos()));app.processEvents();assert (obj.id,0) in view.selected_vertices
    before=deepcopy(obj.footprint);count=window.document.undo_stack.count();view.begin_corner_radius(16,4);assert view._radius_item is not None and obj.footprint==before;QTest.keyClick(view,Qt.Key.Key_Escape);assert obj.footprint==before and window.document.undo_stack.count()==count
    view.begin_corner_radius(16,4);QTest.keyClick(view,Qt.Key.Key_Return);app.processEvents();assert obj.footprint!=before and window.document.undo_stack.count()==count+1;window.document.undo_stack.undo();assert obj.footprint==before

def test_svg_object_selection_refuses_corner_radius_without_one_node(window,app):
    obj=window.create_semantic_shape("REFERENCE");view=window.workspace.views["SVG"];window.workspace.set_workspace("SVG");window.set_svg_edit_mode("OBJECT");window.selection.select(obj.id);before=deepcopy(obj.footprint);count=window.document.undo_stack.count()
    with pytest.raises(ValueError,match="REQUIRES_ONE_SELECTED_NODE"):view.begin_corner_radius(12,4)
    assert obj.footprint==before and window.document.undo_stack.count()==count

def test_svg_node_radius_presets_and_advanced_risk_message_exist_on_real_tools_path(window,app):
    panel=window.tools_panel;window.workspace.set_workspace("SVG");panel.svg_tabs.setCurrentIndex(1);app.processEvents()
    assert panel.svg_radius_preset.count()==3 and panel.svg_radius_preset.currentData()==(32.0,16.0)
    assert panel.svg_radius_apply.text()=="Add Radius"
    assert not panel.svg_radius_warning.isVisible();panel.svg_radius_advanced.setChecked(True);app.processEvents()
    assert panel.svg_radius_warning.isVisible() and "Preview" in panel.svg_radius_warning.text() and "Generate Brushes" in panel.svg_radius_warning.text()

def test_svg_node_radius_preset_dispatches_value_and_physical_grid(window,app):
    obj=window.create_semantic_shape("REFERENCE");view=window.workspace.views["SVG"];window.workspace.set_workspace("SVG");window.tools_panel.svg_tabs.setCurrentIndex(1);window.selection.select(obj.id);window.set_svg_edit_mode("NODE");app.processEvents();item=view.node_items[(obj.id,0)];QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,view.mapFromScene(item.scenePos()));app.processEvents();before=deepcopy(obj.footprint);count=window.document.undo_stack.count()
    window.tools_panel.svg_radius_preset.setCurrentIndex(1);QTest.mouseClick(window.tools_panel.svg_radius_apply,Qt.MouseButton.LeftButton);app.processEvents()
    assert view._radius_operation["radius"]==32 and view._radius_operation["grid_size"]==16 and window.tools_panel.svg_radius_confirm.isVisible()
    QTest.mouseClick(window.tools_panel.svg_radius_confirm,Qt.MouseButton.LeftButton);app.processEvents()
    assert view._radius_operation is None and not window.tools_panel.svg_radius_confirm.isVisible() and obj.footprint!=before and window.document.undo_stack.count()==count+1
    window.document.undo_stack.undo();assert obj.footprint==before

def test_brush_real_edge_modal_preview_confirm_cancel(window,app):
    window.workspace.set_workspace("BRUSH");view=window.workspace.views["BRUSH"];view.set_view_mode("Top");command=__import__("dmd.gui.commands",fromlist=["CreateManualBrushCommand"]).CreateManualBrushCommand(window.document.project,"Gate H",(0,0,0,128,128,128),window.document.notify_content_changed,"physical:qt-h");window.document.push(command);window.workspace.brush_mode.setCurrentText("EDGE");app.processEvents();position=view.mapFromScene(64,0);QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,position);app.processEvents();assert window.selection.selected_component is not None
    obj=next(value for value in window.document.project.physical_world.objects if value.id=="physical:qt-h");before=deepcopy(obj.brushes);count=window.document.undo_stack.count();view.begin_corner_radius(16,4);assert view._radius_items and obj.brushes==before;QTest.keyClick(view,Qt.Key.Key_Escape);assert obj.brushes==before and window.document.undo_stack.count()==count
    view.begin_corner_radius(16,4);QTest.keyClick(view,Qt.Key.Key_Return);app.processEvents();assert obj.brushes!=before and window.document.undo_stack.count()==count+1;window.document.undo_stack.undo();assert obj.brushes==before
