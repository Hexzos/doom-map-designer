import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QPoint,QPointF,QSettings,Qt
from PySide6.QtGui import QColor,QPixmap,QPolygonF,QTransform
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from dmd.gui.main_window import MainWindow
from dmd.gui.commands import CreateBrushAuthoredPathCommand,CreateManualBrushCommand,CreateTechnicalEntityCommand
from dmd.gui.viewports.brush_surface_item import BrushSurfaceItem,face_uv
from dmd.materials.registry import MaterialRegistry,MaterialEntry

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

@pytest.fixture
def window(app,tmp_path):
    w=MainWindow(QSettings(str(tmp_path/"surface.ini"),QSettings.Format.IniFormat))
    w.resize(1100,760);w.workspace.set_workspace("BRUSH");w.show();app.processEvents()
    yield w
    w.close();app.processEvents()

@pytest.mark.parametrize("key",(Qt.Key.Key_Delete,Qt.Key.Key_Backspace))
def test_path_delete_real_key_and_undo(window,app,key):
    view=window.workspace.views["BRUSH"];view.set_view_mode("Top")
    command=CreateBrushAuthoredPathCommand(window.document.project,((0,0,0),(64,0,0),(64,64,0)),False,"XY",16,True,window.document.notify_content_changed)
    window.document.push(command);window.selection.select(command.record["id"]);view.setFocus();app.processEvents()
    count=window.document.undo_stack.count()
    QTest.keyClick(view,key);app.processEvents()
    assert not window.document.project.extensions[command.EXTENSION]["items"]
    assert command.record["id"] not in view.items_by_id
    assert window.document.undo_stack.count()==count+1
    window.document.undo_stack.undo();app.processEvents()
    assert window.document.project.extensions[command.EXTENSION]["items"][0]==command.record
    window.document.undo_stack.redo()
    assert not window.document.project.extensions[command.EXTENSION]["items"]

@pytest.mark.parametrize("confirm",(Qt.Key.Key_Return,None))
def test_player_mouse_rotation_confirm_cancel_history(window,app,confirm):
    view=window.workspace.views["BRUSH"];view.set_view_mode("Top")
    entity={"id":"test-spawn","kind":"PLAYER_SPAWN","name":"Player","classname":"info_player_start","origin":[64,64,0],"angle":0}
    window.document.push(CreateTechnicalEntityCommand(window.document.project,entity,window.document.notify_content_changed))
    window.selection.select(entity["id"]);view.setFocus();app.processEvents()
    def angle():return window.document.project.physical_world.extensions["org.doom-map-designer.technical-entities-v1"][0]["angle"]
    start=QPoint(140,140);QTest.mouseMove(view.viewport(),start);QTest.keyClick(view,Qt.Key.Key_R)
    count=window.document.undo_stack.count()
    QTest.mouseMove(view.viewport(),start+QPoint(45,0));app.processEvents()
    assert view._keyboard_transform["amount"]==45 and angle()==0
    if confirm:QTest.keyClick(view,confirm)
    else:QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,start+QPoint(45,0))
    app.processEvents();assert angle()==45 and window.document.undo_stack.count()==count+1
    window.document.undo_stack.undo();assert angle()==0
    window.document.undo_stack.redo();assert angle()==45
    QTest.keyClick(view,Qt.Key.Key_R);QTest.mouseMove(view.viewport(),start+QPoint(70,0));QTest.keyClick(view,Qt.Key.Key_Escape)
    assert angle()==45 and window.document.undo_stack.count()==count+1

@pytest.mark.parametrize("name,preview,expected",(
    ("textures/stone",None,True),("textures/raw.tga",None,True),
    ("models/trim","textures/trim.dds",True),("sounds/test.wav",None,False),
    ("guis/test.gui",None,False),("textures/readme.txt",None,False)))
def test_material_browser_asset_filter(name,preview,expected):
    assert MaterialRegistry.is_texture_entry(MaterialEntry(name,"test.mtr","BASE",0,preview_image=preview)) is expected

def test_face_uv_mapping_tracks_camera_and_renders(window,app):
    view=window.workspace.views["BRUSH"]
    command=CreateManualBrushCommand(window.document.project,"UV box",(0,0,0,128,128,128),window.document.notify_content_changed)
    window.document.push(command)
    pix=QPixmap(8,8);pix.fill(QColor("#df8040"))
    view._texture_pixmap=lambda material:pix
    view.set_view_mode("Free");view.regenerate();app.processEvents()
    from dmd.project import PlaneSolidService
    brush=command.created.brushes[0];vertices=PlaneSolidService().analyze(brush).metrics.vertices
    def verify():
        faces=view._project_brush_faces(brush,vertices);assert faces
        for _,index,polygon,uv,target in faces:
            source=QPolygonF([QPointF(u*8,v*8) for u,v in uv]);dest=QPolygonF([QPointF(*p) for p in target]);transform=QTransform()
            assert QTransform.quadToQuad(source,dest,transform)
            # Project an interior face point, not just the four control corners.
            points=[p for p in vertices if abs(sum(v*n for v,n in zip(p,(brush.planes[index].a,brush.planes[index].b,brush.planes[index].c)))+brush.planes[index].d)<1e-5]
            center=tuple(sum(p[i] for p in points)/len(points) for i in range(3))
            from dmd.gui.viewports.first_person_noclip import project_point
            expected=project_point(center,view.navigation.state,view.viewport().width(),view.viewport().height())
            if expected:
                u,v=face_uv(center,brush.planes[index],brush.surfaces[index]);actual=transform.map(QPointF(u*8,v*8))
                assert actual.x()==pytest.approx(expected[0],abs=1e-5)
                assert actual.y()==pytest.approx(expected[1],abs=1e-5)
        assert any(isinstance(item,BrushSurfaceItem) for item in view.items_by_id.values())
        assert not view.viewport().grab().isNull()
    verify();view.navigation.look(15,5);view.regenerate();verify()

def test_textured_pixels_stay_on_world_face_across_free_camera_motion(window,app):
    from PySide6.QtGui import QPainter
    from dmd.gui.viewports.first_person_noclip import project_point
    view=window.workspace.views["BRUSH"]
    command=CreateManualBrushCommand(window.document.project,"UV sample",(0,0,0,128,128,128),window.document.notify_content_changed)
    window.document.push(command);window.selection.clear()
    pix=QPixmap(128,128);pix.fill(QColor("red"));painter=QPainter(pix);painter.fillRect(64,0,64,128,QColor("lime"));painter.end()
    view._texture_pixmap=lambda material:pix
    view.set_view_mode("Free");camera=view.navigation.state
    camera.position=(64,-256,180);camera.yaw=0;camera.pitch=-15
    for offset in (0,25):
        camera.position=(64+offset,-256,180);view.regenerate();app.processEvents()
        capture=view.viewport().grab().toImage()
        for x,expected in ((35.3,"red"),(39.3,"green")):
            projected=project_point((x,0,45.3),camera,view.viewport().width(),view.viewport().height())
            point=view.mapFromScene(QPointF(*projected[:2]));color=capture.pixelColor(point)
            assert (color.red()>180 and color.green()<80) if expected=="red" else (color.green()>180 and color.red()<80)

def test_multiple_starts_warn_without_deleting_or_changing_export_policy():
    from dmd.project import DMDProject
    from dmd.project.validation_report import PhysicalValidationService
    project=DMDProject.new("Starts")
    entities=[{"id":str(i),"name":f"Spawn {i}","kind":"PLAYER_SPAWN","classname":"info_player_start","origin":[0,0,0],"angle":0} for i in range(2)]
    project.physical_world.extensions["org.doom-map-designer.technical-entities-v1"]=entities
    report=PhysicalValidationService().validate_world(project)
    warning=next(item for item in report.diagnostics if item.code=="MULTIPLE_PLAYER_STARTS")
    assert warning.object_id=="1" and warning.severity=="WARNING"
    assert len(entities)==2 and report.valid
