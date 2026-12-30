import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from base64 import b64decode
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtWidgets import QApplication,QDockWidget

from dmd.gui.main_window import MainWindow
from dmd.materials import MaterialRegistry
from dmd.project import DMDProject,PhysicalObject
from dmd.gui.selection import ComponentRef
from dmd.gui.viewports.first_person_noclip import CAMERA_DEFAULT_VERTICAL_FOV
from dmd.core.geometry import create_box_brush


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8-7.ini"),QSettings.Format.IniFormat));value.workspace.set_workspace("BRUSH");value.workspace.views["BRUSH"].set_view_mode("Top");value.show();app.processEvents();yield value;value.close();app.processEvents()


def game(tmp_path,duplicate=False):
    root=tmp_path/"Doom 3";base=root/"base";base.mkdir(parents=True)
    with ZipFile(base/"pak000.pk4","w") as archive:archive.writestr("materials/base.mtr","textures/dmd/base { qer_editorimage textures/dmd/base }")
    with ZipFile(base/"pak001.pk4","w") as archive:archive.writestr("materials/override.mtr",("textures/dmd/base { diffusemap textures/dmd/new }" if duplicate else "textures/dmd/second { }") )
    return root


def game_with_preview(tmp_path):
    root=tmp_path/"Doom Preview";base=root/"base";base.mkdir(parents=True);tga=b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
    with ZipFile(base/"pak000.pk4","w") as archive:archive.writestr("materials/preview.mtr","textures/dmd/preview { qer_editorimage textures/dmd/preview }");archive.writestr("textures/dmd/preview.tga",tga)
    return root


def test_game_path_mounts_multiple_pk4_without_extraction_and_reports_overrides(tmp_path):
    root=game(tmp_path,True);registry=MaterialRegistry.from_profile({"base_path":"base"},root);report=registry.reload();stats=registry.vfs.stats()
    assert stats["mounted_pk4"]==2 and report.materials_indexed==1 and report.duplicates_resolved==1
    assert any(item.code=="MATERIAL_OVERRIDE_RESOLVED" for item in report.diagnostics)
    assert not list((root/"base").glob("materials/*"))


def test_invalid_game_path_and_missing_pk4_are_explicit(tmp_path):
    missing=MaterialRegistry.from_profile({"base_path":"base"},tmp_path/"missing");missing.reload();assert any(item.code=="GAME_ROOT_NOT_FOUND" for item in missing.diagnostics())
    root=tmp_path/"empty";(root/"base").mkdir(parents=True);empty=MaterialRegistry.from_profile({"base_path":"base"},root);empty.reload();assert any(item.code=="NO_PK4_FOUND" for item in empty.diagnostics())


def test_materials_is_floatable_lower_dock_with_direct_game_path(window):
    dock=window.docks["Materials"];assert isinstance(dock,QDockWidget) and dock.features()&QDockWidget.DockWidgetFeature.DockWidgetFloatable
    assert window.material_browser.game_path.objectName()=="doom3GamePath" and window.material_browser.browse_game.objectName()=="browseDoom3GamePath"
    view_menu=next(action.menu() for action in window.menuBar().actions() if action.text()=="View");panels_menu=next(action.menu() for action in view_menu.actions() if action.text()=="Panels");assert any(action.text()=="Materials" for action in panels_menu.actions())


def test_tga_preview_decodes_directly_from_pk4_memory(window,tmp_path):
    window.material_browser.set_project(window.document.project,game_with_preview(tmp_path),{"base_path":"base"});item=window.material_browser.list.item(0)
    window.material_browser.list.setCurrentItem(item);window.material_browser._preview(item)
    assert window.material_browser.preview.pixmap() is not None and not window.material_browser.preview.pixmap().isNull()


def test_material_assignment_scope_and_brush_texture_preview(window,tmp_path,app):
    project=DMDProject.new("Material View");project.physical_world.objects.append(PhysicalObject("physical:mat","Material Brush","BRUSH_GROUP",(create_box_brush(0,0,0,64,64,64),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:mat:0"]}));window.document.replace_project(project);window.material_browser.set_project(project,game_with_preview(tmp_path),{"base_path":"base"});window.workspace.brush_mode.setCurrentText("BRUSH");window.selection.select("brush:mat:0");app.processEvents();assert window.material_browser.assign_button.text()=="Assign to 1 Selected Brush"
    window.assign_material_to_selection("textures/dmd/preview");app.processEvents();item=window.workspace.views["BRUSH"].items_by_id["brush:mat:0"];assert not item.brush().texture().isNull()
    window.workspace.brush_mode.setCurrentText("FACE");window.selection.select_component(ComponentRef("physical:mat","brush:mat:0","FACE","face:0",0));app.processEvents();assert window.material_browser.assign_button.text()=="Assign to Selected Face"


def test_default_free_camera_fov_is_conservative_and_configurable(window):
    assert CAMERA_DEFAULT_VERTICAL_FOV==45 and window.workspace.views["3D"].navigation.free.state.fov_y==45
    window.tools_panel.camera_fov.setValue(65);assert window.workspace.views["3D"].navigation.free.state.fov_y==65 and window.workspace.views["BRUSH"].navigation.free.state.fov_y==65


def test_material_browser_is_virtual_hierarchy_without_vfs_console(window,tmp_path):
    window.material_browser.set_project(window.document.project,game(tmp_path),{"base_path":"base"});root=window.material_browser.folders.topLevelItem(0);assert root.text(0)=="Other / Unclassified" and root.child(0).text(0)=="textures" and window.material_browser.list.count();assert window.material_browser.findChild(type(window.material_browser.summary),"materialVfsDiagnostics") is None;assert "VFS material scan" in window.output_panel.toPlainText()


def test_technical_is_icon_card_grid_and_auto_light_has_two_states(window):
    palette=window.tools_panel.technical_palette;assert palette.viewMode()==palette.ViewMode.IconMode and palette.count()==4
    assert all(not palette.item(i).icon().isNull() for i in range(4));assert not window.tools_panel.auto_light_propose.isHidden() and window.tools_panel.auto_light_active.isHidden()


@pytest.mark.parametrize("kind",["PLAYER_SPAWN","POINT_LIGHT","PROJECTED_LIGHT","VISPORTAL"])
def test_technical_drop_commit_selects_for_inspector_and_undo(window,kind):
    before=window.document.undo_stack.count();window._place_technical(kind,(64,64,0));entity=window.document.project.physical_world.extensions["org.doom-map-designer.technical-entities-v1"][-1]
    assert entity["kind"]==("LIGHT" if "LIGHT" in kind else kind) and window.selection.primary_id==entity["id"] and window.document.undo_stack.count()==before+1
    window.document.undo_stack.undo();assert not any(item["id"]==entity["id"] for item in window.document.project.physical_world.extensions["org.doom-map-designer.technical-entities-v1"])


def test_build_validation_populates_problems_and_output(window):
    project=DMDProject.new("Validation");project.physical_world.objects.append(PhysicalObject("physical:ok","Safe","BRUSH_GROUP",(create_box_brush(0,0,0,64,64,64),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:ok"]}));window.document.replace_project(project);window.selection.select("physical:ok");window._run_brush_tool("validate_selection")
    assert "Validation" in window.ready_status.text() and "Validation" in window.output_panel.toPlainText()


def test_visibility_changes_state_without_deleting_model(window):
    project=window.document.project;project.physical_world.objects.append(PhysicalObject("physical:ok","Safe","BRUSH_GROUP",(create_box_brush(0,0,0,64,64,64),),properties={"provenance":"MANUAL_PHYSICAL","brush_ids":["brush:ok"]}));window.workspace.set_project(project);window.selection.select("physical:ok");count=len(project.physical_world.objects);window._run_brush_tool("hide_physical");assert len(project.physical_world.objects)==count and project.physical_world.objects[0].properties["physical_hidden"]
    window._run_brush_tool("show_all_physical");assert len(project.physical_world.objects)==count and not project.physical_world.objects[0].properties["physical_hidden"]
