import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QPoint,QSettings,Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.deck import Deck
from dmd.gui.main_window import MainWindow
from dmd.gui.preferences import NavigationProfile
from dmd.gui.preferences.settings import PROFILE_BINDINGS
from dmd.gui.viewports import SpatialView
from dmd.gui.viewports.physical2d import _project as project_brush,_screen_delta,_world_delta
from dmd.gui.viewports.spatial_navigation import SpatialNavigationService
from dmd.project import CommitScope,ConfigureExtrusionCommand,DMDProject,ExtrusionWorkflowService,PhysicalCommitService,PlaneSolidService,SemanticObject,derive_physical_status,dmd_created_properties,physical_fingerprint


def room(value,x,height,base_z=0,deck="deck:ground"):
    props=dmd_created_properties();props.update({"height_preset":"CUSTOM" if height==224 else {96:"LOW",128:"STANDARD",160:"TALL"}[height],"z_offset":base_z})
    return SemanticObject(value,value.replace(":"," ").title(),"ROOM",deck,footprint=((x,0),(x+128,0),(x+128,128),(x,128)),height=height,thickness=16,base_z=base_z,construction="HOLLOW",properties=props)

def height_project():
    value=DMDProject.new("M14.11 Corrective");value.add_deck(Deck("deck:ground","Ground",1,0));value.add_deck(Deck("deck:upper","Upper",2,320));value.semantic_world.objects.extend((room("room:low",0,96),room("room:standard",192,128),room("room:tall",384,160),room("room:custom",576,224),room("room:raised",768,128,64),room("room:deck",960,128,320,"deck:upper")));PhysicalCommitService().commit(value,PhysicalCommitService().propose(value,scope=CommitScope.ALL));return value

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"corrective.ini"),QSettings.Format.IniFormat));project=height_project();value.document.project=project;value._project_changed(project);yield value;value.close()

def vertical_bounds(proposal,object_id):
    unit=next(unit for unit in proposal.units if unit.semantic_object_id==object_id);values=[]
    for brush in unit.physical_object.brushes:values.extend(v[2] for v in PlaneSolidService().analyze(brush).metrics.vertices)
    return min(values),max(values)

def test_2_5d_top_is_default_and_full_camera_set_is_available(window):
    assert window.workspace.views["ASSEMBLY"].view_mode is SpatialView.TOP
    assert [item.value for item in SpatialView]==["Free","Perspective","Top","Bottom","Front","Back","Left","Right"]

def test_brush_top_uses_same_world_y_up_orientation_as_2_5d(window):
    brush=window.workspace.views["BRUSH"];brush.set_view_mode("Top")
    projected=project_brush(((16,32,0),),SpatialView.TOP,brush.navigation.state,brush.viewport().width(),brush.viewport().height(),brush.free_zoom)
    assert projected==[(16,-32)]
    assert _world_delta(SpatialView.TOP,16,-32)==(16,32,0)
    assert _screen_delta(SpatialView.TOP,(16,32,0))==(16,-32)

def test_2_5d_orthographic_grid_fills_the_entire_viewport(window):
    view=window.workspace.views["ASSEMBLY"];view.set_view("Top");view.resize(1200,480)
    class Recorder:
        def __init__(self):self.lines=[]
        def setPen(self,_pen):pass
        def drawLine(self,start,end):self.lines.append((start,end))
    recorder=Recorder();view._draw_world_grid(recorder)
    vertical=[line for line in recorder.lines if line[0].x()==line[1].x()]
    horizontal=[line for line in recorder.lines if line[0].y()==line[1].y()]
    assert vertical and horizontal
    assert all(line[0].y()==0 and line[1].y()==view.height() for line in vertical)
    assert all(line[0].x()==0 and line[1].x()==view.width() for line in horizontal)
    assert min(line[0].x() for line in vertical)<32 and max(line[0].x() for line in vertical)>view.width()-32
    assert min(line[0].y() for line in horizontal)<32 and max(line[0].y() for line in horizontal)>view.height()-32

def test_dmd_standard_safe_bindings_and_optional_numpad():
    bindings=PROFILE_BINDINGS[NavigationProfile.DMD_STANDARD];assert bindings["forward"]=="Up" and bindings["up"]=="PageUp" and "W" not in bindings.values()
    assert SpatialNavigationService.direction_for_key(Qt.Key.Key_8)==None
    assert SpatialNavigationService.direction_for_key(Qt.Key.Key_8,Qt.KeyboardModifier.KeypadModifier)=="forward"

def test_continuous_time_based_motion_and_strafe_does_not_rotate():
    nav=SpatialNavigationService();yaw=nav.state.yaw;start=nav.state.position;nav.press("right");assert nav.state.position==start;nav._last_tick=10.0;assert nav.tick(10.025);after_hold=nav.state.position;nav.release("right")
    assert start!=after_hold and nav.state.yaw==yaw
    hold_distance=sum((after_hold[i]-start[i])**2 for i in range(3))**.5;assert 7<hold_distance<9

def test_forward_and_strafe_use_camera_local_basis_at_multiple_yaws():
    displacements=[]
    for yaw in (0,45,90,180):
        nav=SpatialNavigationService();nav.state.yaw=yaw;start=nav.state.position;nav.move("forward",.1);displacements.append(tuple(round(nav.state.position[i]-start[i],4) for i in range(3)))
    assert len(set(displacements))==4 and all(value[2]==0 for value in displacements)
    nav=SpatialNavigationService();nav.state.yaw=37;nav.state.pitch=42;start=nav.state.position;yaw,pitch=nav.state.yaw,nav.state.pitch;nav.move("left",.1);left=tuple(nav.state.position[i]-start[i] for i in range(2));forward=(__import__('math').sin(__import__('math').radians(yaw)),__import__('math').cos(__import__('math').radians(yaw)));assert abs(left[0]*forward[0]+left[1]*forward[1])<1e-8 and (nav.state.yaw,nav.state.pitch)==(yaw,pitch)

def test_arrow_and_vertical_free_movement_are_camera_only(window):
    view=window.workspace.views["ASSEMBLY"];view.set_view("Free");before=view.camera.position;undo=window.document.undo_stack.count();dirty=window.document.dirty
    for key in (Qt.Key.Key_Up,Qt.Key.Key_Left,Qt.Key.Key_PageUp):view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress,key,Qt.KeyboardModifier.NoModifier))
    view.navigation.update(.025)
    assert view.camera.position!=before and window.document.undo_stack.count()==undo and window.document.dirty==dirty

def test_orthographic_does_not_free_fly(window):
    view=window.workspace.views["ASSEMBLY"];view.set_view("Front");before=view.camera.position;view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress,Qt.Key.Key_Up,Qt.KeyboardModifier.NoModifier));assert view.camera.position==before

def test_per_view_state_and_resets(window):
    view=window.workspace.views["ASSEMBLY"];view.set_view("Top");view.camera.pan_x=77;view.set_view("Free");view.camera.yaw=99;view.set_view("Top");assert view.camera.pan_x==77
    view.reset_camera();assert view.camera.pan_x==0;view.set_view("Free");assert view.camera.yaw==99;view.reset_all_views();assert view.camera.yaw!=99

def test_height_custom_offset_and_deck_z_reach_candidate_geometry(window):
    proposal=PhysicalCommitService().propose(window.workspace.views["ASSEMBLY"].project,scope=CommitScope.ALL)
    assert vertical_bounds(proposal,"room:low")==(-16,112) and vertical_bounds(proposal,"room:standard")==(-16,144) and vertical_bounds(proposal,"room:tall")==(-16,176)
    assert vertical_bounds(proposal,"room:custom")==(-16,240);assert vertical_bounds(proposal,"room:raised")== (48,208);assert vertical_bounds(proposal,"room:deck")== (304,464)

def test_preview_after_generation_uses_current_proposal_without_physical_mutation():
    project=DMDProject.new("Proposal vs Physical");project.add_deck(Deck("deck:ground","Ground",1,0));project.semantic_world.objects.append(room("room:a",0,128));workflow=ExtrusionWorkflowService();commit=PhysicalCommitService();commit.commit(project,commit.propose(project,scope=CommitScope.ALL));before=physical_fingerprint(project.physical_world.objects);physical_bounds=vertical_bounds(commit.propose(project,scope=CommitScope.ALL),"room:a")
    ConfigureExtrusionCommand(project,workflow.express_changes(project,"deck:ground","TALL")).redo();tall=workflow.proposal(project,"deck:ground");assert vertical_bounds(tall,"room:a")==(-16,272) and physical_fingerprint(project.physical_world.objects)==before and physical_bounds==(-16,144) and derive_physical_status(project.semantic_world.get("room:a")).value=="PHYSICAL_STALE"
    ConfigureExtrusionCommand(project,workflow.express_changes(project,"deck:ground","LOW",thickness=24)).redo();low=workflow.proposal(project,"deck:ground");assert vertical_bounds(low,"room:a")==(-24,152) and physical_fingerprint(project.physical_world.objects)==before
    commit.commit(project,low);assert physical_fingerprint(project.physical_world.objects)!=before and derive_physical_status(project.semantic_world.get("room:a")).value=="CURRENT"

def test_manual_vertical_proposal_remains_editable_when_source_xy_is_locked():
    project=height_project();obj=project.semantic_world.get("room:standard");assert obj.properties.get("authoring_locked");changes=ExtrusionWorkflowService().manual_changes(project,(obj.id,),"CUSTOM",224,48,20);ConfigureExtrusionCommand(project,changes).redo();assert obj.height==224 and obj.base_z==48 and obj.thickness==20 and derive_physical_status(obj).value=="PHYSICAL_STALE"

def test_preview_button_rebuilds_current_height_after_physical_generation(window):
    panel=window.workspace.extrusion_panel;before=physical_fingerprint(window.document.project.physical_world.objects);panel.height_preset.setCurrentText("Tall");panel.preview();tall=vertical_bounds(window.workspace.views["ASSEMBLY"].brush_proposal,"room:standard");assert tall==(-16,272) and physical_fingerprint(window.document.project.physical_world.objects)==before
    panel.height_preset.setCurrentText("Low");panel.preview();low=vertical_bounds(window.workspace.views["ASSEMBLY"].brush_proposal,"room:standard");assert low==(-16,144) and physical_fingerprint(window.document.project.physical_world.objects)==before and "preview valid" in panel.summary.text()

def test_generate_regenerate_button_states_make_mutation_boundary_explicit(window):
    panel=window.workspace.extrusion_panel;panel.refresh();assert panel.generate_button.text()=="Generate Brushes" and not panel.generate_button.isEnabled();panel.height_preset.setCurrentText("Tall");panel.preview();assert panel.generate_button.text()=="Regenerate Brushes" and panel.generate_button.isEnabled() and "Preview valid" in panel.proposal_physical.text();panel.generate();assert panel.generate_button.text()=="Generate Brushes" and not panel.generate_button.isEnabled() and "generated" in panel.proposal_physical.text()

def test_brush_view_set_and_free_navigation(window):
    view=window.workspace.views["BRUSH"]
    for mode in SpatialView:view.set_view_mode(mode.value);assert view.view_mode is mode
    view.set_view_mode("Free");before=view.navigation.state.position;view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress,Qt.Key.Key_PageUp,Qt.KeyboardModifier.NoModifier));assert view.navigation.state.position==before;view.navigation.update(.025);assert view.navigation.state.position!=before

def test_brush_selection_is_non_mutating(window):
    view=window.workspace.views["BRUSH"];view.set_view_mode("Top");view.show();QApplication.processEvents();ids=tuple(view.items_by_id)[:2];undo=window.document.undo_stack.count();dirty=window.document.dirty
    window.selection.select(ids[0]);window.selection.select(ids[1],toggle=True);assert set(window.selection.selected_ids)==set(ids);window.selection.select(ids[0],toggle=True);assert window.selection.selected_ids==(ids[1],);assert window.document.undo_stack.count()==undo and window.document.dirty==dirty

def test_brush_shift_click_contract(window):
    view=window.workspace.views["BRUSH"];window.workspace.set_workspace("BRUSH");view.set_view_mode("Top");window.show();QApplication.processEvents();items=list(view.items_by_id.values());first=items[0];second=next(item for item in items if item.sceneBoundingRect().center().x()>first.sceneBoundingRect().center().x()+100);p1=view.mapFromScene(first.sceneBoundingRect().center());p2=view.mapFromScene(second.sceneBoundingRect().center());first_id=view.itemAt(p1).data(0);second_id=view.itemAt(p2).data(0)
    QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,p1);QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ShiftModifier,p2);assert view.items_by_id[first_id].data(1) in window.selection.selected_ids and view.items_by_id[second_id].data(1) in window.selection.selected_ids
    first_group=view.items_by_id[first_id].data(1);second_group=view.items_by_id[second_id].data(1);QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ShiftModifier,p1);assert first_group not in window.selection.selected_ids and second_group in window.selection.selected_ids

def test_contextual_brush_lock_hide_show_and_transform_are_actionable(window):
    brush_id=next(iter(window.workspace.views["BRUSH"].items_by_id));window.selection.select(brush_id);window.tools_panel.brush_action_requested.emit("advanced_unlock_component");before=window.document.undo_stack.count();window.tools_panel.brush_action_requested.emit("move_physical_x");assert window.document.undo_stack.count()==before+1
    window.tools_panel.brush_action_requested.emit("lock_physical");obj,_=__import__('dmd.project',fromlist=['PhysicalEditingService']).PhysicalEditingService().find(window.document.project,brush_id);assert obj.properties["physical_locked"]
    window.tools_panel.brush_action_requested.emit("unlock_physical");window.tools_panel.brush_action_requested.emit("hide_physical");assert obj.properties["physical_hidden"];window.tools_panel.brush_action_requested.emit("show_all_physical");assert not obj.properties["physical_hidden"]

def test_mmb_pan_is_unified_in_svg_and_non_free_spatial_views(window):
    start=QPoint(100,100);end=QPoint(132,124)
    svg=window.workspace.views["SVG"];window.workspace.set_workspace("SVG");before=svg.transform();QTest.mousePress(svg.viewport(),Qt.MouseButton.MiddleButton,pos=start);QTest.mouseMove(svg.viewport(),end);QTest.mouseRelease(svg.viewport(),Qt.MouseButton.MiddleButton,pos=end);assert svg.transform()!=before
    assembly=window.workspace.views["ASSEMBLY"];window.workspace.set_workspace("ASSEMBLY");assembly.set_view("Top");before=(assembly.camera.pan_x,assembly.camera.pan_y);QTest.mousePress(assembly,Qt.MouseButton.MiddleButton,pos=start);QTest.mouseMove(assembly,end);QTest.mouseRelease(assembly,Qt.MouseButton.MiddleButton,pos=end);assert (assembly.camera.pan_x,assembly.camera.pan_y)!=before
    brush=window.workspace.views["BRUSH"];window.workspace.set_workspace("BRUSH");brush.set_view_mode("Top");before=brush.mapToScene(brush.viewport().rect().center());QTest.mousePress(brush.viewport(),Qt.MouseButton.MiddleButton,pos=start);QTest.mouseMove(brush.viewport(),end);QTest.mouseRelease(brush.viewport(),Qt.MouseButton.MiddleButton,pos=end);assert brush.mapToScene(brush.viewport().rect().center())!=before

def test_mmb_is_mouse_look_in_free_not_pan(window):
    view=window.workspace.views["ASSEMBLY"];view.set_view("Free");position=view.camera.position;yaw=view.camera.yaw;QTest.mousePress(view,Qt.MouseButton.MiddleButton,pos=QPoint(100,100));QTest.mouseMove(view,QPoint(130,100));QTest.mouseRelease(view,Qt.MouseButton.MiddleButton,pos=QPoint(130,100));assert view.camera.position==position and view.camera.yaw!=yaw

def test_svg_tools_are_functional_and_palette_creation_is_connected(window):
    panel=window.tools_panel;assert panel.primitive_palette.count()==11;before=len(window.document.project.semantic_world.objects);window.selection.clear();panel.svg_create_requested.emit("ROOM","RECTANGLE");created=window.document.project.semantic_world.objects[-1];assert len(window.document.project.semantic_world.objects)==before+1 and created.kind=="REFERENCE"
    view=window.workspace.views["SVG"];assert view.has_frozen_authoring();before=len(window.document.project.semantic_world.objects);view.primitive_dropped.emit("CORRIDOR","L_SHAPE",0,320,192);created=window.document.project.semantic_world.objects[-1];assert len(window.document.project.semantic_world.objects)==before+1 and created.kind=="REFERENCE" and (max(x for x,_ in created.footprint)-min(x for x,_ in created.footprint),max(y for _,y in created.footprint)-min(y for _,y in created.footprint))==(384,384)

def test_right_tools_use_navigable_tabs_and_brush_scope_switches_cleanly(window):
    assert [window.tools_panel.svg_tabs.tabText(i) for i in range(window.tools_panel.svg_tabs.count())]==["Create","Edit","Semantic","Deck"] and [window.tools_panel.brush_tabs.tabText(i) for i in range(window.tools_panel.brush_tabs.count())]==["Create","Edit","CSG","Technical"];window.selection.select(window.document.project.physical_world.objects[0].id);window.tools_panel.brush_action_requested.emit("brush_selection_mode");assert window.workspace.brush_mode.currentText()=="BRUSH" and not window.selection.selected_ids;window.tools_panel.brush_action_requested.emit("group_selection_mode");assert window.workspace.brush_mode.currentText()=="GROUP / OBJECT"

def test_brush_mode_cycles_overlapping_generated_components_individually(window):
    view=window.workspace.views["BRUSH"];window.workspace.set_workspace("BRUSH");view.set_view_mode("Top");window.workspace.brush_mode.setCurrentText("BRUSH");view.show();QApplication.processEvents();item=next(iter(view.items_by_id.values()));point=view.mapFromScene(item.sceneBoundingRect().center());QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=point);first=window.selection.primary_id;QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=point);second=window.selection.primary_id;assert first in view.items_by_id and second in view.items_by_id and first!=second

def test_mmb_pans_every_non_free_brush_camera(window):
    view=window.workspace.views["BRUSH"];window.workspace.set_workspace("BRUSH");start=QPoint(90,90);end=QPoint(126,112)
    for mode in ("Perspective","Top","Bottom","Front","Back","Left","Right"):
        view.set_view_mode(mode);before=view.mapToScene(view.viewport().rect().center());QTest.mousePress(view.viewport(),Qt.MouseButton.MiddleButton,pos=start);QTest.mouseMove(view.viewport(),end);QTest.mouseRelease(view.viewport(),Qt.MouseButton.MiddleButton,pos=end);assert view.mapToScene(view.viewport().rect().center())!=before

def test_preview_and_generate_buttons_emit_visible_success_logs(window):
    panel=window.workspace.extrusion_panel;panel.height_preset.setCurrentText("Tall");panel.preview_button.click();assert "2.5D Preview success" in window.output_panel.toPlainText() and panel.preview_view.brush_proposal;panel.generate_button.click();assert "Physical Generate success" in window.output_panel.toPlainText()

def test_delete_key_signal_path_removes_svg_vector_undoably(window):
    window.workspace.set_workspace("SVG");window.selection.clear();created=window.create_semantic_shape_at("REFERENCE","RECTANGLE",640,640);before=len(window.document.project.semantic_world.objects);window.selection.select(created.id);window.workspace.views["SVG"].delete_requested.emit();assert len(window.document.project.semantic_world.objects)==before-1;window.document.undo_stack.undo();assert len(window.document.project.semantic_world.objects)==before

def test_2_5d_exposes_only_the_generable_brush_proposal(window):
    assert window.workspace.assembly_mode.count()==1 and window.workspace.assembly_mode.currentText()=="Brush Proposal" and window.workspace.views["ASSEMBLY"].brush_proposal is not None

def test_semantic_color_palette_supports_selection_and_drop_assignment(window):
    assert window.tools_panel.semantic_palette.count()==6;obj=window.create_semantic_shape_at("REFERENCE","RECTANGLE",800,640);window.selection.select(obj.id);window.tools_panel.semantic_assign_requested.emit("ROOM");assert obj.kind=="ROOM";window.workspace.views["SVG"].semantic_dropped.emit("CORRIDOR",obj.id);assert obj.kind=="CORRIDOR" and "Semantic assignment" in window.output_panel.toPlainText()

def test_delete_in_3d_resolves_generated_owner_semantic_id(window):
    window.workspace.set_workspace("3D");obj=window.document.project.physical_world.objects[0];semantic_id=obj.semantic_object_id;before=len(window.document.project.physical_world.objects);window.selection.select(semantic_id);window.workspace.views["3D"].delete_requested.emit();assert len(window.document.project.physical_world.objects)==before-1;window.document.undo_stack.undo();assert len(window.document.project.physical_world.objects)==before

def test_generated_group_can_be_moved_visually_and_undone(window):
    view=window.workspace.views["BRUSH"];window.workspace.set_workspace("BRUSH");view.set_view_mode("Top");view.show();QApplication.processEvents();item=next(iter(view.items_by_id.values()));point=view.mapFromScene(item.sceneBoundingRect().center());before=physical_fingerprint(window.document.project.physical_world.objects);count=window.document.undo_stack.count();QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=point);QTest.mouseMove(view.viewport(),point+QPoint(48,0));QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=point+QPoint(48,0));assert window.document.undo_stack.count()==count+1 and physical_fingerprint(window.document.project.physical_world.objects)!=before;window.document.undo_stack.undo();assert physical_fingerprint(window.document.project.physical_world.objects)==before

def test_reset_layout_is_independent_from_camera(window):
    view=window.workspace.views["ASSEMBLY"];view.set_view("Free");view.camera.yaw=123;window.reset_editor_layout();assert view.camera.yaw==123
