import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint,QPointF,QSettings,Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.drop_router import DmdDropPayload,MIME_TECHNICAL
from dmd.persistence.dmd_v1 import deserialize_project, serialize_project
from dmd.project.technical_authoring import find_technical
from dmd.exporters.doom3_map_exporter import Doom3MapExporter


@pytest.fixture(scope="module")
def app(): return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"gate_e.ini"),QSettings.Format.IniFormat));value.workspace.set_workspace("BRUSH");view=value.workspace.views["BRUSH"];view.set_view_mode("Top");value.resize(1100,760);value.show();app.processEvents();yield value;value.close();app.processEvents()


def _place(window,app,button_name,scene=(96,96)):
    kinds={"playerSpawnButton":"PLAYER_SPAWN","pointLightButton":"POINT_LIGHT","projectedLightButton":"PROJECTED_LIGHT","visportalButton":"VISPORTAL"};kind=kinds[button_name];window.tools_panel.brush_tabs.setCurrentIndex(3);view=window.workspace.views["BRUSH"];point=view.mapFromScene(*scene);mime=DmdDropPayload(MIME_TECHNICAL,f"technical:{kind}",kind,{}).to_mime_data();event=QDropEvent(QPointF(point),Qt.DropAction.CopyAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier);event._dmd_mime=mime;view.dropEvent(event);app.processEvents();return find_technical(window.document.project,window.selection.primary_id)


def test_player_real_ui_create_select_tree_inspector_move_rotate_scale_delete_undo(window,app):
    player=_place(window,app,"playerSpawnButton",(101,99));assert player["classname"]=="info_player_start" and tuple(player["origin"])==(96,-96,0);entity_id=player["id"]
    assert window.project_panel.item_for_id(entity_id) is not None and entity_id in window.workspace.views["BRUSH"].items_by_id
    assert window.inspector.title.text()=="PLAYER SPAWN" and window.inspector.technical_classname.text()=="info_player_start"
    view=window.workspace.views["BRUSH"];start=view.mapFromScene(96,96);pixels=round(16*abs(view.transform().m11()));count=window.document.undo_stack.count();QTest.keyClick(view,Qt.Key.Key_G);QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,start);QTest.mouseMove(view.viewport(),start+QPoint(pixels,0));QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,start+QPoint(pixels,0));app.processEvents();assert find_technical(window.document.project,entity_id)["origin"][0]==112 and window.document.undo_stack.count()==count+1
    QTest.mouseMove(view.viewport(),QPoint(100,100));QTest.keyClick(view,Qt.Key.Key_R);QTest.mouseMove(view.viewport(),QPoint(115,100));QTest.keyClick(view,Qt.Key.Key_Return);app.processEvents();assert find_technical(window.document.project,entity_id)["angle"]==15
    count=window.document.undo_stack.count();QTest.keyClick(view,Qt.Key.Key_S);assert window.document.undo_stack.count()==count and "PLAYER_SPAWN_SCALE_NOT_SUPPORTED" in window.ready_status.text()
    window.delete_selected();assert all(item.get("id")!=entity_id for item in window.document.project.physical_world.extensions["org.doom-map-designer.technical-entities-v1"]);window.document.undo_stack.undo();assert find_technical(window.document.project,entity_id)["angle"]==15


def test_point_light_actual_ui_radius_inspector_delete_undo(window,app):
    light=_place(window,app,"pointLightButton",(160,96));entity_id=light["id"];assert light["light_type"]=="POINT" and entity_id in window.workspace.views["BRUSH"].items_by_id
    count=window.document.undo_stack.count();window.inspector.light_radius_x.setValue(224);window.inspector.light_radius_x.editingFinished.emit();app.processEvents();assert find_technical(window.document.project,entity_id)["light_radius"][0]==224 and window.document.undo_stack.count()==count+1
    window.delete_selected();window.document.undo_stack.undo();assert find_technical(window.document.project,entity_id)["light_radius"][0]==224


def test_projected_light_and_visportal_ui_persistence_and_owned_delete(window,app):
    projected=_place(window,app,"projectedLightButton",(224,96));view=window.workspace.views["BRUSH"];QTest.mouseMove(view.viewport(),QPoint(100,100));QTest.keyClick(view,Qt.Key.Key_R);QTest.mouseMove(view.viewport(),QPoint(115,100));QTest.keyClick(window.workspace.views["BRUSH"],Qt.Key.Key_Return);assert find_technical(window.document.project,projected["id"])["light_target"]!=[0,0,-256] or find_technical(window.document.project,projected["id"])["light_right"]!=[128,0,0]
    from dmd.core.geometry import create_box_brush
    from dmd.project import PhysicalObject
    project=window.document.project
    for index,bounds in enumerate(((60,0,0,68,30,100),(60,70,0,68,100,100),(60,30,0,68,70,20),(60,30,80,68,70,100))):project.physical_world.objects.append(PhysicalObject(f"frame:{index}","Frame","BRUSH_GROUP",(create_box_brush(*bounds,"textures/common/caulk"),),properties={"brush_ids":[f"brush:frame:{index}"]}))
    opening={"id":"opening:gate-e","bounds":[60,30,20,68,70,80],"contact_axis":"x"};project.physical_world.openings.append(opening);window.tools_panel.visportal_advanced.setChecked(True);window.selection.select(opening["id"])
    window._place_technical("VISPORTAL",(256,192,0));assert window._visportal_proposal.can_commit;window._run_brush_tool("accept_visportal");portal=find_technical(project,window.selection.primary_id);portal_id=portal["id"];owned=portal["owned_physical_ids"][0];assert any(obj.id==owned and obj.properties.get("technical_owner_id")==portal_id for obj in project.physical_world.objects);assert portal_id in window.workspace.views["BRUSH"].items_by_id
    text=serialize_project(window.document.project);loaded=deserialize_project(text);assert serialize_project(loaded)==text;assert find_technical(loaded,portal_id)["owned_physical_ids"]==[owned]
    window.delete_selected();assert not any(obj.id==owned for obj in window.document.project.physical_world.objects);window.document.undo_stack.undo();assert any(obj.id==owned for obj in window.document.project.physical_world.objects)


@pytest.mark.parametrize("grid,point,expected",[(8,(101,99),(104,-96,0)),(16,(101,99),(96,-96,0)),(32,(101,99),(96,-96,0))])
def test_shared_grid_snap_placement(window,app,grid,point,expected):
    window.grid.set_value(grid);entity=_place(window,app,"pointLightButton",point);assert tuple(entity["origin"])==expected


def test_snap_off_preserves_arbitrary_technical_coordinates(window,app):
    from dmd.gui.snapping import SnapMode
    window.snap.set_enabled(SnapMode.GRID,False);entity=_place(window,app,"pointLightButton",(101.25,99.5));assert entity["origin"][0]==pytest.approx(101.25,abs=1) and entity["origin"][1]==pytest.approx(-99.5,abs=1)


def test_player_create_delete_are_two_distinct_undo_transactions(window,app):
    before=window.document.undo_stack.count();player=_place(window,app,"playerSpawnButton",(64,64));entity_id=player["id"];assert window.document.undo_stack.count()==before+1;window.delete_selected();assert window.document.undo_stack.count()==before+2;window.document.undo_stack.undo();assert find_technical(window.document.project,entity_id);window.document.undo_stack.undo()
    with pytest.raises(ValueError,match="TECHNICAL_ENTITY_NOT_FOUND"):find_technical(window.document.project,entity_id)


def test_tree_and_viewport_use_identical_technical_ids(window,app):
    entity=_place(window,app,"projectedLightButton",(192,160));entity_id=entity["id"];view=window.workspace.views["BRUSH"];window.selection.clear();QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,view.mapFromScene(192,160));app.processEvents();assert window.selection.primary_id==entity_id
    item=window.project_panel.item_for_id(entity_id);window.selection.clear();item.setSelected(True);window.project_panel._tree_changed();assert window.selection.primary_id==entity_id


def test_gate_e_canonical_export_contains_entities_and_no_helper_brushes(tmp_path):
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location('gate_e_fixture',Path(__file__).parent/'support'/'generate_m15_4_gate_e_validation.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);build=module.build
    project=build();path=Doom3MapExporter().export_project(project.as_map_project(),tmp_path/"gate_e.map",include_player_start=True,include_light=False);text=path.read_text(encoding="utf-8");assert text.count('"classname" "info_player_start"')==1;assert '"angle" "90"' in text;assert '"light_radius" "220 180 160"' in text;assert '"light_target" "-96 0 -64"' in text;assert "textures/editor/visportal" in text;assert text.count("brushDef3")==7


def test_technical_numeric_text_field_keeps_delete_and_undo_local(window,app):
    light=_place(window,app,"pointLightButton",(128,224));entity_id=light["id"];count=window.document.undo_stack.count();editor=window.inspector.light_radius_x.lineEdit();editor.setFocus();editor.selectAll();QTest.keyClicks(editor,"123");QTest.keyClick(editor,Qt.Key.Key_Backspace);QTest.keyClick(editor,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier);app.processEvents();assert find_technical(window.document.project,entity_id);assert window.document.undo_stack.count()==count
