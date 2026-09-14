import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtCore import QPoint,QSettings,Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QScrollArea

from dmd.core.deck import Deck
from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.gui.selection import ComponentRef,SelectionService
from dmd.gui.transforms import TransformService
from dmd.gui.commands import TransformPhysicalGroupsCommand
from dmd.project import BoundaryConnectionService,ConfigureExtrusionCommand,DMDProject,ExtrusionWorkflowService,PhysicalObject,SemanticObject,dmd_created_properties
from dmd.project.resolved_construction import ResolvedBoundarySegment,ResolvedCorridorConstruction,build_resolved_corridor_shell


def _app():return QApplication.instance() or QApplication([])


def _physical_project():
    project=DMDProject.new("M15 Closure")
    project.physical_world.objects.extend((
        PhysicalObject("p:a","A","BRUSH_GROUP",(create_box_brush(0,0,0,64,64,64),),properties={"brush_ids":["brush:a"]}),
        PhysicalObject("p:b","B","BRUSH_GROUP",(create_box_brush(96,0,0,160,64,64),),properties={"brush_ids":["brush:b"]}),
    ))
    return project


def test_brush_texture_display_modes_are_view_only_and_available_in_toolbar(tmp_path):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"texture-modes.ini"),QSettings.Format.IniFormat));window.document.replace_project(_physical_project());view=window.workspace.views["BRUSH"]
    assert [window.workspace.brush_texture_display.itemText(i) for i in range(window.workspace.brush_texture_display.count())]==["Full Textures","No Textures","Selected Textures","Visible Textures"]
    before=window.document.undo_stack.count()
    calls=[];original=view._texture_pixmap;view._texture_pixmap=lambda material:(calls.append(material),None)[1]
    for label,mode in (("No Textures","NONE"),("Selected Textures","SELECTED"),("Visible Textures","VISIBLE"),("Full Textures","FULL")):
        calls.clear();window.workspace.brush_texture_display.setCurrentText(label);app.processEvents();assert view.texture_display_mode==mode
        if mode in {"NONE","SELECTED"}:assert calls==[]
    assert window.document.undo_stack.count()==before
    view._texture_pixmap=original
    window.close()


def test_viewport_toolbar_scrolls_horizontally_instead_of_enforcing_central_width(tmp_path):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"responsive-toolbar.ini"),QSettings.Format.IniFormat));window.workspace.set_workspace("BRUSH");window.resize(760,520);window.show();app.processEvents();brush_page=window.workspace.stack.currentWidget();scroller=brush_page.findChild(QScrollArea,"viewportControlScroller");assert scroller is not None and scroller.minimumWidth()==0
    scroller.resize(300,scroller.height());app.processEvents();assert scroller.horizontalScrollBar().maximum()>0 and scroller.verticalScrollBar().maximum()==0
    start=scroller.horizontalScrollBar().value();scroller.horizontalScrollBar().setValue(start+80);assert scroller.horizontalScrollBar().value()>start
    window.close()


def test_shift_face_selection_assigns_one_material_command_to_all_faces(tmp_path):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"multi-face.ini"),QSettings.Format.IniFormat));window.document.replace_project(_physical_project());window.workspace.set_workspace("BRUSH");view=window.workspace.views["BRUSH"];view.set_view_mode("Top");window.workspace.brush_mode.setCurrentText("FACE");window.show();app.processEvents()
    QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,view.mapFromScene(32,-32));QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ShiftModifier,view.mapFromScene(128,-32));app.processEvents()
    faces=window.selection.selected_components;assert len(faces)==2 and all(value.component_type=="FACE" for value in faces)
    count=window.document.undo_stack.count();window.assign_material_to_selection("textures/test/multi");assert window.document.undo_stack.count()==count+1
    for face in faces:
        obj=next(value for value in window.document.project.physical_world.objects if value.id==face.physical_object_id);index=obj.properties["brush_ids"].index(face.brush_id);assert obj.brushes[index].surfaces[face.topology_index].material=="textures/test/multi"
    window.document.undo_stack.undo();assert all(surface.material=="_emptyname" for obj in window.document.project.physical_world.objects for brush in obj.brushes for surface in brush.surfaces);window.close()


def test_shift_rotation_uses_exact_45_degree_increments_only_while_held():
    assert TransformService.constrained_rotation(43.1,False)==43.1
    assert TransformService.constrained_rotation(43.1,True)==45
    assert TransformService.constrained_rotation(91.0,True)==90
    assert TransformService.constrained_rotation(179.0,True)==180
    assert TransformService.constrained_rotation(268.0,True)==270


def test_free_camera_navigation_preserves_multi_face_selection_and_escape_clears(tmp_path):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"persistent-faces.ini"),QSettings.Format.IniFormat));window.document.replace_project(_physical_project());window.workspace.set_workspace("BRUSH");view=window.workspace.views["BRUSH"];view.set_view_mode("Free");window.workspace.brush_mode.setCurrentText("FACE");window.show();app.processEvents()
    first=ComponentRef("p:a","brush:a","FACE","face:a",0);second=ComponentRef("p:b","brush:b","FACE","face:b",0);window.selection.select_component(first);window.selection.select_component(second,additive=True);before=window.selection.selected_components
    center=view.viewport().rect().center();QTest.mousePress(view.viewport(),Qt.MouseButton.MiddleButton,pos=center);QTest.mouseMove(view.viewport(),center+QPoint(20,10));QTest.mouseRelease(view.viewport(),Qt.MouseButton.MiddleButton,pos=center+QPoint(20,10));app.processEvents();assert window.selection.selected_components==before
    QTest.keyClick(view,Qt.Key.Key_Escape);app.processEvents();assert window.selection.selected_components==() and window.selection.selected_ids==();window.close()


def test_two_independent_commands_are_two_exact_undo_redo_steps():
    from PySide6.QtGui import QUndoStack
    project=_physical_project();stack=QUndoStack();original=project.physical_world.objects[0].brushes
    stack.push(TransformPhysicalGroupsCommand(project,("p:a",),"MOVE",(16,0,0)))
    first=project.physical_world.objects[0].brushes;stack.push(TransformPhysicalGroupsCommand(project,("p:a",),"MOVE",(16,0,0)));second=project.physical_world.objects[0].brushes
    assert stack.count()==2 and second!=first!=original
    stack.undo();assert project.physical_world.objects[0].brushes==first
    stack.undo();assert project.physical_world.objects[0].brushes==original
    stack.redo();assert project.physical_world.objects[0].brushes==first
    stack.redo();assert project.physical_world.objects[0].brushes==second


def test_perspective_alt_arrows_orbit_four_exact_positions_and_preserve_free_state(tmp_path):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"perspective-quarter.ini"),QSettings.Format.IniFormat));window.document.replace_project(_physical_project());window.workspace.set_workspace("BRUSH");view=window.workspace.views["BRUSH"];free_position=view.navigation.free.state.position;view.set_view_mode("Perspective");start=view.navigation.state.position;window.show();app.processEvents()
    for _ in range(4):QTest.keyClick(view,Qt.Key.Key_Right,Qt.KeyboardModifier.AltModifier);app.processEvents()
    assert view.navigation.state.position==start and view.navigation.free.state.position==free_position
    QTest.keyClick(view,Qt.Key.Key_Left,Qt.KeyboardModifier.AltModifier);app.processEvents();left=view.navigation.state.position
    QTest.keyClick(view,Qt.Key.Key_Right,Qt.KeyboardModifier.AltModifier);app.processEvents();assert view.navigation.state.position==start and left!=start
    window.close()


def test_dirty_close_cancel_and_close_buttons_follow_real_qt_close_route(tmp_path,monkeypatch):
    app=_app();app.setProperty("dmd_test_close_prompt",True);window=MainWindow(QSettings(str(tmp_path/"dirty-close.ini"),QSettings.Format.IniFormat));window.document.replace_project(_physical_project());window.document.push(TransformPhysicalGroupsCommand(window.document.project,("p:a",),"MOVE",(16,0,0)));assert window.document.dirty
    monkeypatch.setattr(QMessageBox,"warning",lambda *args,**kwargs:QMessageBox.StandardButton.Cancel);cancel=QCloseEvent();window.closeEvent(cancel);assert not cancel.isAccepted()
    monkeypatch.setattr(QMessageBox,"warning",lambda *args,**kwargs:QMessageBox.StandardButton.Close);close=QCloseEvent();window.closeEvent(close);assert close.isAccepted();app.setProperty("dmd_test_close_prompt",False)


def test_close_confirmation_compares_qt_button_by_value(tmp_path,monkeypatch):
    app=_app();app.setProperty("dmd_test_close_prompt",True);window=MainWindow(QSettings(str(tmp_path/"close-value.ini"),QSettings.Format.IniFormat));returned=QMessageBox.StandardButton(int(QMessageBox.StandardButton.Close));monkeypatch.setattr(QMessageBox,"warning",lambda *args,**kwargs:returned);assert window._confirm_discard_changes();app.setProperty("dmd_test_close_prompt",False);window.close()


def test_clean_document_closes_without_confirmation(tmp_path,monkeypatch):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"clean-close.ini"),QSettings.Format.IniFormat));window.document.replace_project(_physical_project());called=[];monkeypatch.setattr(window,"_confirm_discard_changes",lambda:called.append(True) or False);event=QCloseEvent();window.closeEvent(event);assert event.isAccepted() and not called


def _corridor(finish=None):
    properties=dmd_created_properties()
    if finish:properties["connection_finish"]=finish
    return SemanticObject("corridor","Corridor","CORRIDOR","deck:1",footprint=((0,0),(128,0),(128,64),(0,64)),height=128,thickness=16,construction="HOLLOW",properties=properties)


def _resolution():
    return ResolvedCorridorConstruction("corridor",(((0,0),(128,0),(128,64),(0,64)),),(
        ResolvedBoundarySegment("corridor",0,(0,0),(128,0),"EXTERIOR_BOUNDARY"),
        ResolvedBoundarySegment("corridor",1,(128,0),(128,64),"MERGED_INTERNAL_BOUNDARY"),
        ResolvedBoundarySegment("corridor",2,(128,64),(0,64),"EXTERIOR_BOUNDARY"),
        ResolvedBoundarySegment("corridor",3,(0,64),(0,0),"EXTERIOR_BOUNDARY"),
    ))


def test_room_covered_straight_is_default_and_diagonal_reveal_is_preserved():
    straight=build_resolved_corridor_shell(_corridor(),_resolution()).wall_brushes
    diagonal=build_resolved_corridor_shell(_corridor("DIAGONAL_REVEAL"),_resolution()).wall_brushes
    assert len(straight)==len(diagonal)==3
    assert straight[0].planes!=diagonal[0].planes


def test_room_covered_opening_uses_corridor_clear_width_while_reveal_uses_outer_width():
    def proposal(finish):
        project=DMDProject.new("Connection Finish");project.add_deck(Deck("deck:1","Deck 1",1,0));props=dmd_created_properties();room=SemanticObject("room","Room","ROOM","deck:1",footprint=((0,0),(128,0),(128,128),(0,128)),height=128,thickness=16,construction="HOLLOW",properties=dict(props));corridor=SemanticObject("corridor","Corridor","CORRIDOR","deck:1",footprint=((32,128),(96,128),(96,256),(32,256)),height=128,thickness=16,construction="HOLLOW",properties=dict(props));project.semantic_world.objects.extend((room,corridor));BoundaryConnectionService().refresh_project(project);ConfigureExtrusionCommand(project,ExtrusionWorkflowService().express_changes(project,"deck:1","STANDARD",thickness=16,connection_finish=finish)).redo();return ExtrusionWorkflowService().proposal(project,"deck:1")
    straight=proposal("ROOM_COVERED_STRAIGHT");diagonal=proposal("DIAGONAL_REVEAL")
    assert straight.can_commit and diagonal.can_commit
    assert straight.opening_records[0]["width"]==32 and diagonal.opening_records[0]["width"]==64


def test_2_5d_advanced_exposes_persistent_connection_finish(tmp_path):
    app=_app();window=MainWindow(QSettings(str(tmp_path/"finish.ini"),QSettings.Format.IniFormat));project=DMDProject.new("Finish");project.add_deck(Deck("deck:1","Deck 1",1,0));project.semantic_world.objects.append(_corridor());window.document.replace_project(project);panel=window.workspace.extrusion_panel
    assert panel.connection_finish.currentData()=="ROOM_COVERED_STRAIGHT" and panel.connection_finish.parent() is not None
    panel.connection_finish.setCurrentIndex(1);changes=panel.apply_express();assert changes["corridor"]["connection_finish"]=="DIAGONAL_REVEAL" and project.semantic_world.get("corridor").properties["connection_finish"]=="DIAGONAL_REVEAL"
    window.close()
