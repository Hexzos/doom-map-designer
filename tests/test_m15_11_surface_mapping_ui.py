import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QSettings,QPoint,Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.gui.commands import CreateManualBrushCommand
from dmd.gui.surface_mapping_panel import SurfaceMappingPanel
from dmd.gui.viewports.brush_surface_item import face_uv
from dmd.project import PhysicalEditingService,PlaneSolidService
from dmd.persistence.dmd_v1 import serialize_project,deserialize_project

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

@pytest.fixture
def window(app,tmp_path):
    w=MainWindow(QSettings(str(tmp_path/"mapping.ini"),QSettings.Format.IniFormat));w.resize(1000,700);w.workspace.set_workspace("BRUSH");w.show();app.processEvents()
    yield w
    w.close();app.processEvents()

def add(window,bounds):
    command=CreateManualBrushCommand(window.document.project,"Texture test",bounds,window.document.notify_content_changed)
    window.document.push(command);return command.created.id

def mapping_tab(window,app):
    dock=window.docks["Materials"];dock.show();dock.raise_();app.processEvents()
    tabs=window.material_browser.tabs
    QTest.mouseClick(tabs.tabBar(),Qt.MouseButton.LeftButton,pos=tabs.tabBar().tabRect(1).center())
    app.processEvents();return window.material_browser.mapping

def click(panel,button,app):
    panel.scroll.ensureWidgetVisible(button);app.processEvents()
    QTest.mouseClick(button,Qt.MouseButton.LeftButton);app.processEvents()

def test_materials_presets_apply_to_groups_and_undo(window,app):
    window.selection.set_selection([add(window,(0,0,0,128,64,192)),add(window,(256,0,0,512,128,64))])
    panel=mapping_tab(window,app)
    assert isinstance(panel,SurfaceMappingPanel) and len(panel.targets)==12
    assert not hasattr(window.inspector,"surface_mapping_button") and panel.advanced_body.isHidden()
    count=window.document.undo_stack.count();panel.preset.setCurrentIndex(panel.preset.findData(256))
    click(panel,panel.apply_size,app)
    assert window.document.undo_stack.count()==count+1
    assert all(s.scale_u==1/256 and s.scale_v==1/256 for o in window.document.project.physical_world.objects for b in o.brushes for s in b.surfaces)
    window.document.undo_stack.undo()
    assert all(s.scale_u==.125 for o in window.document.project.physical_world.objects for b in o.brushes for s in b.surfaces)
    window.document.undo_stack.redo();loaded=deserialize_project(serialize_project(window.document.project))
    assert all(s.scale_u==1/256 for o in loaded.physical_world.objects for b in o.brushes for s in b.surfaces)

def test_advanced_custom_xy(window,app):
    window.selection.select(add(window,(0,0,0,128,128,128)));panel=mapping_tab(window,app)
    panel.scroll.ensureWidgetVisible(panel.advanced);app.processEvents()
    QTest.mouseClick(panel.advanced,Qt.MouseButton.LeftButton,pos=QPoint(12,10));app.processEvents()
    assert panel.advanced_body.isVisible()
    panel.size_u.setValue(300);panel.size_v.setValue(150);count=window.document.undo_stack.count()
    click(panel,panel.apply_custom,app)
    assert window.document.undo_stack.count()==count+1
    assert all(s.scale_u==1/300 and s.scale_v==1/150 for s in window.document.project.physical_world.objects[0].brushes[0].surfaces)
    panel.advanced.setChecked(False);assert panel.advanced_body.isHidden()

def test_fit_nonzero_origin_uses_individual_face_extents_and_undo(window,app):
    object_id=add(window,(37,-123,16,165,133,208));window.selection.select(object_id)
    project=window.document.project;brush=project.physical_world.objects[0].brushes[0]
    ref=PhysicalEditingService().refs(project)[0]
    original=list(brush.surfaces);planes=list(brush.planes);original_properties=dict(project.physical_world.objects[0].properties);dialog=mapping_tab(window,app)
    count=window.document.undo_stack.count();click(dialog,dialog.fit,app)
    assert window.document.undo_stack.count()==count+1 and brush.planes==planes
    vertices=PlaneSolidService().analyze(brush).metrics.vertices
    for i,plane in enumerate(brush.planes):
        points=[p for p in vertices if abs(sum(p[j]*n for j,n in enumerate((plane.a,plane.b,plane.c)))+plane.d)<1e-5]
        uv=[face_uv(p,plane,brush.surfaces[i]) for p in points]
        for axis in (0,1):
            assert min(p[axis] for p in uv)==pytest.approx(0)
            assert max(p[axis] for p in uv)==pytest.approx(1)
    window.document.undo_stack.undo();assert brush.surfaces==original
    assert project.physical_world.objects[0].properties==original_properties

def test_tabs_and_draft_never_commit(window,app):
    window.selection.select(add(window,(0,0,0,64,64,64)));panel=mapping_tab(window,app)
    before=serialize_project(window.document.project);count=window.document.undo_stack.count()
    panel.size_u.setValue(2048);panel.preset.setCurrentIndex(4);window.material_browser.tabs.setCurrentIndex(0)
    assert serialize_project(window.document.project)==before and window.document.undo_stack.count()==count

def test_shared_materials_tabs_dock_and_empty_selection(window,app):
    browser=window.material_browser;panel=browser.mapping;registry=browser.registry
    assert [browser.tabs.tabText(i) for i in range(browser.tabs.count())]==["Textures","Texture Mapping"]
    for workspace in ("SVG","ASSEMBLY","BRUSH","3D"):
        window.workspace.set_workspace(workspace);app.processEvents()
        assert window.material_browser is browser and browser.mapping is panel and browser.registry is registry
    window.selection.clear();window._sync_brush_operation_ui()
    assert not panel.apply_size.isEnabled() and not panel.apply_custom.isEnabled() and not panel.fit.isEnabled()
    assert "Select" in panel.scope.text()
    dock=window.docks["Materials"];dock.setFloating(True);app.processEvents()
    assert dock.widget() is browser and browser.mapping is panel
    window.reset_editor_layout();app.processEvents()
    assert dock in window.tabifiedDockWidgets(window.docks["Inspector"])
