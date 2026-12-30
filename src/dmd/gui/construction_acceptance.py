"""Extra readouts for --m19-smoke. Only operates on the isolated diagnostic document."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from dmd.project.model import DMDProject
from dmd.project.xyz import revision
from dmd.persistence import DmdProjectStore


def capture_activity(w,out,key):
    """Evidence only. Read actual widget geometry and rendered window in the smoke process."""
    import json
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QPushButton
    from dmd.gui.runtime import is_frozen
    c=w.construction
    QTest.qWait(220)
    pix=w.grab()
    path=out/(key+'.png')
    assert not path.exists() and pix.save(str(path))
    def bounds(widget):
        point=widget.mapTo(w,QPoint(0,0))
        return [point.x(),point.y(),widget.width(),widget.height()]
    viewport=w.workspace.views[c.current]
    info=dict(frozen=is_frozen(),workspace=c.current,activity=c.activity,tool=w.desktop.title.text(),
              selection=list(w.selection.selected_ids),component=str(w.selection.selected_component),
              left=bounds(c.left),right=bounds(c.right),viewport=bounds(viewport),
              logical=[w.width(),w.height()],pixels=[pix.width(),pix.height()],
              dpi=w.logicalDpiX(),scale=w.devicePixelRatioF(),
              panels=[k for k,d in w.docks.items() if d.isVisible()],
              buttons={b.text():bounds(b) for b in c.right.findChildren(QPushButton) if b.isVisible()},
              advanced=bool(getattr(c.active,'advanced',None) and c.active.advanced.isChecked())
              if key in ('E','F') else False)
    path.with_suffix('.json').write_text(json.dumps(info,indent=2),encoding='utf8')


def exercise(w,out,check,timed):
    c = w.construction
    doc = w.document
    view = c.view
    def shot(name):
        QTest.qWait(120)
        check(name+'_capture',w.grab().save(str(out/(name+'.png'))))
    def open_tool(title):
        c.search.setText(title)
        item = next(c.list.item(i) for i in range(c.list.count()) if c.list.item(i).text()==title)
        c.list.scrollToItem(item)
        QTest.qWait(50)
        QTest.mouseClick(c.list.viewport(),Qt.MouseButton.LeftButton,pos=c.list.visualItemRect(item).center())
        QTest.qWait(100)
        check('catalog_'+title,c.active is not None and not c.active.isWindow() and c.active.accept_button.isVisible())
        return c.active
    w.resize(1440,900)
    c.activities['Design'].trigger()
    c.svg_actions[0].trigger()
    w.frame_project()
    capture_activity(w,out,'B')
    check('svg_design',doc.project.semantic_world.objects[0].kind=='ROOM')
    shot('design')
    c.svg_actions[2].trigger()
    c.svg_actions[3].trigger()
    panel=w.workspace.extrusion_panel
    panel.preview()
    w.desktop.frame_extrusion()
    capture_activity(w,out,'C')
    check('extrude_preview',panel.current_proposal.can_commit)
    panel.generate()
    check('extruded',bool(doc.project.physical_world.objects))
    doc.undo_stack.setClean()
    doc.replace_project(DMDProject.new('Construction'))
    w.grid.set_value(16)
    w.resize(1280,720)
    c.physical.trigger()
    check('catalog',w.workspace.current=='3D' and c.list.count()>=25)
    shot('catalog')
    d=open_tool('Rooms + straight corridor')
    d.fields['route'].setCurrentIndex(d.fields['route'].findData('WEST'))
    check('invalidated',not d.accept_button.isEnabled())
    QTest.qWait(550)
    check('connected_preview',d.accept_button.isEnabled() and not doc.project.physical_world.objects,d.status.text())
    shot('route')
    c.cancel()
    d=open_tool('Standard room')
    d.fields['size'].setValue(320)
    d.fields['room_height'].setValue(192)
    d.preview()
    check('native_preview',d.accept_button.isEnabled(),d.status.text())
    d.accept_button.click()
    p=doc.project
    check('native_accept',len(p.physical_world.objects)==1 and doc.undo_stack.count()==1)
    group=p.physical_world.objects[0]
    w.selection.set_selection((group.id,))
    before=revision(p)
    d=open_tool('Flat floor platform')
    d.preview()
    check('floor_profile',d.accept_button.isEnabled() and revision(p)==before,d.status.text())
    shot('floor')
    camera=(view.camera.position,view.camera.pitch,view.camera.yaw,view.camera.distance)
    timed('to_precision',lambda:c.views.activated.emit(1))
    check('precision',c.physical.isChecked() and w.workspace.current=='BRUSH' and c.active is None)
    shot('precision')
    for level in ('BRUSH','FACE','EDGE','VERTEX','GROUP / OBJECT'):
        w.workspace.brush_mode.setCurrentText(level)
        check('precision_'+level,w.selection.mode.value==level.split(' ')[-1])
    timed('to_construction',lambda:c.views.activated.emit(0))
    check('camera_grid',camera==(view.camera.position,view.camera.pitch,view.camera.yaw,view.camera.distance) and w.grid.value==16)
    c.activities['Build'].trigger()
    d=open_tool('Pillar')
    check('switch',view._generation_preview is None and revision(p)==before)
    c.repeat.setChecked(True)
    w.selection.set_selection((group.id,))
    c.inside.click()
    check('inside_camera',view.camera.pitch==-89 and revision(p)==before)
    QTest.qWait(250)
    c.cancel()
    w.selection.clear()
    w.workspace.spatial_selection.setCurrentText('Brush')
    pt=view._project((160,192,0)).toPoint()
    QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=pt)
    check('brush_click',w.selection.primary_id in group.properties['brush_ids'])
    w.workspace.spatial_selection.setCurrentText('Object')
    w.selection.set_selection((group.id,))
    d=open_tool('Pillar')
    c.repeat.setChecked(True)
    for i,x in enumerate((160,224)):
        pt=view._project((x,192,0)).toPoint()
        timed('pillar_pick_'+str(i),lambda:QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=pt))
        check('placement_'+str(i),d.accept_button.isEnabled() and d.fields['x'].value()==x,d.status.text())
        if not i:
            d.fields['height'].setValue(48)
            QTest.qWait(400)
            check('edited_preview',d.accept_button.isEnabled(),d.status.text())
            w.resize(1440,900)
            c.search.clear()
            c.list.scrollToTop()
            view.camera.pitch=-27
            view.camera.yaw=42
            w.frame_project()
            view.navigation.dolly_perspective(1.45)
            capture_activity(w,out,'D')
            w.resize(1280,720)
            c.inside.click()
            QTest.qWait(180)
            shot('pillar')
        d.accept_button.click()
        check('repeat_'+str(i),c.active is d and not d.accept_button.isEnabled() and view._generation_preview is None)
    QTest.keyClick(view,Qt.Key.Key_Escape)
    check('repeat_exit',c.active is None and doc.undo_stack.count()==3)
    after=revision(p)
    doc.undo_stack.undo()
    check('separate_undo',len(p.physical_world.objects)==2)
    doc.undo_stack.redo()
    check('repeat_redo',revision(p)==after)
    w.selection.set_selection((group.id,))
    d=open_tool('Stairs')
    d.fields['x'].setValue(64)
    d.fields['y'].setValue(64)
    d.preview()
    check('stairs',d.accept_button.isEnabled(),d.status.text())
    shot('stairs')
    d.fields['x'].setValue(1024)
    d.preview()
    check('blocked_stairs',not d.accept_button.isEnabled() and view._generation_preview is None)
    c.cancel()
    check('clean_cancel',revision(p)==after)
    d=open_tool('Solid pipe / Octagon X')
    for name,value in dict(x=80,y=64,z=64).items():
        d.fields[name].setValue(value)
    d.preview()
    check('solid_pipe',d.accept_button.isEnabled(),d.status.text())
    c.cancel()
    store=DmdProjectStore()
    path=out/'native.dmd'
    store.save_as(p,path)
    check('native_reload',revision(store.open(path))==after)
    # Exercise MAP serialization in memory. No output level is created.
    from dmd.exporters.doom3_map_exporter import Doom3MapExporter
    from pathlib import Path
    from unittest.mock import patch
    with patch.object(Path,'write_text') as output:
        Doom3MapExporter().export_project(p.as_map_project(),out/'memory.map')
        check('map_serialization',output.call_args.args[0].count('brushDef3')==8 and not (out/'memory.map').exists())
    doc.undo_stack.setClean()
    w.grid.set_value(8)
    doc.replace_project(DMDProject.new('Corridor check'))
    c.activities['Design'].trigger()
    c.svg_actions[1].trigger()
    check('corridor',doc.project.semantic_world.objects[0].kind=='CORRIDOR')
    doc.undo_stack.setClean()
