"""Bounded diagnostic for the integrated candidate, with an isolated fixture directory."""
import json
import traceback
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from dmd.gui.runtime import is_frozen
from dmd.gui.selection.service import ComponentRef
from dmd.persistence import DmdProjectStore
from dmd.project.brush_replica import generate_replica
from dmd.project.xyz import extract, revision
from dmd.project.faces import normal


def run(w,args):
    report=Path(args.smoke_output)
    root=Path(args.project)
    out=report.with_suffix('.run')
    out.mkdir()
    checks=dict(frozen=is_frozen())
    store=DmdProjectStore()
    def check(name,condition,detail=''):
        if not condition:
            raise RuntimeError(f"{name} {detail}")
        checks[name]=True
    def timed(name,fn):
        start=perf_counter()
        result=fn()
        checks[name+'_ms']=(perf_counter()-start)*1000
        return result
    def click(button):
        QTest.mouseClick(button,Qt.MouseButton.LeftButton)
    def load(name):
        w.document.undo_stack.setClean()
        w.document.replace_project(store.open(root/(name+'.dmd')))
        w.workspace_actions['3D'].trigger()
        w.frame_project()
        QTest.qWait(200)
        return w.document.project
    def choose(oid,n):
        s=extract(w.document.project,[oid])
        index=next(i for i,p in enumerate(s.pieces[0].planes) if normal(p)==n)
        bid=s.keys[0][1]
        w.selection.select_component(ComponentRef(oid,bid,'FACE',f'{bid}:face:{index}',index))
    try:
        w.document.autosave_timer.stop()
        w.show()
        from dmd.gui.construction_acceptance import exercise,capture_activity
        w.resize(1440,900)
        capture_activity(w,out,'A')
        start=w.desktop.home
        from PySide6.QtWidgets import QPushButton
        check('start_card',start.isVisible())
        click(start.findChild(QPushButton,'confirm'))
        check('start_dismissed',not start.isVisible())
        w.grid.set_value(8)
        w.workspace_actions['BRUSH'].trigger()
        QTest.qWait(120)
        check('2D',w.workspace.views['BRUSH'].isVisible())
        view=w.workspace.views['3D']
        build=next(a.menu() for a in w.menuBar().actions() if a.text().replace('&','')=='Build')
        action=next(a for a in build.actions() if 'Edit Face' in a.text())
        check('help','Wall Shaping' in action.toolTip() or 'Wall Shaping' in action.statusTip())
        check('inspector','Inspector' in w.docks)
        exercise(w,out,check,timed)
        w.resize(1440,900)
        p=load('F03')
        check('connected',len(p.physical_world.openings)==2)
        for thickness in (False,True):
            w.selection.set_selection(('physical:generated:semantic:room-a',))
            (w.show_wall_thickness if thickness else w.show_wall_shaping)()
            dialog=w.floor_ceiling_dialog
            oid='physical:generated:semantic:room-a'
            key=(oid,f'brush:{oid}:5' if thickness else f'brush:{oid}:2')
            if thickness:
                dialog.components.setCurrentIndex(dialog.context.entries[key])
                QTest.qWait(450)
                check('thickness',dialog.accept_button.isEnabled(),dialog.status.text())
            else:
                check('wall',bool(dialog.context.entries))
            dialog.reject()
        p=load('Manual')
        view.camera.pitch=-30
        view.camera.yaw=42
        view.frame_project()
        QTest.qWait(200)
        check('OpenGL',view.isValid() and not view.grabFramebuffer().isNull())
        before=revision(p)
        action.trigger()
        d=w.structural_elements_dialog
        QTest.qWait(180)
        def visible():
            for hit in view._geometry_hits:
                if hit[2]!='sample':continue
                pt=hit[1].boundingRect().center().toPoint()
                h=view._exact_hit(pt,unique=True)
                if h and h[2]=='sample':return pt,h[3]
            raise RuntimeError("No visible sample")
        point,component=timed('pick',visible)
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(view,QMouseEvent(QEvent.Type.MouseMove,point,view.mapToGlobal(point),
            Qt.MouseButton.NoButton,Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier))
        QTest.qWait(120)
        check('hover',d.hover==component)
        timed('click_to_preview',lambda:QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=point))
        check('picked',d.component==component and d.accept_button.isEnabled(),d.status.text())
        d.fields[0].setValue(3)
        check('grid_rejection',not d.accept_button.isEnabled(),d.status.text())
        d.fields[0].setValue(8)
        w.grid.set_value(16)
        check('grid_change',not d.accept_button.isEnabled())
        w.grid.set_value(8)
        timed('preview',d.preview)
        check('transient',revision(p)==before and d.accept_button.isEnabled(),d.status.text())
        capture_activity(w,out,'E')
        frame=view._generation_preview
        click(d.advanced)
        capture_activity(w,out,'F')
        check('details',d.plane_details.isVisible() and frame is view._generation_preview)
        click(d.advanced)
        check('capture',view.grabFramebuffer().save(str(out/'preview.png')) and d.grab().save(str(out/'face.png')))
        timed('accept',lambda:click(d.accept_button))
        after=revision(p)
        check('displacement',after!=before and w.document.undo_stack.count()==1,d.status.text())
        timed('undo',w.document.undo_stack.undo)
        check('undo',revision(p)==before)
        timed('redo',w.document.undo_stack.redo)
        check('redo',revision(p)==after)
        w.document.undo_stack.undo()
        for cancel in (True,False):
            action.trigger()
            d=w.structural_elements_dialog
            choose('sample',(0,0,-1))
            click(d.anchor)
            choose('support',(0,0,1))
            check('anchor_preview',d.accept_button.isEnabled(),d.status.text())
            if cancel:
                d.grab().save(str(out/'anchor.png'))
                QTest.keyClick(d,Qt.Key.Key_Escape)
                check('cancel',revision(p)==before and w.document.undo_stack.index()==0)
            else:
                w.construction.repeat.setChecked(True)
                click(d.accept_button)
                check('anchor_repeat',w.construction.active is d and d.source and not d.accept_button.isEnabled())
                d.reject()
                check('copy',len(p.physical_world.objects)==3,d.status.text())
        store.save_as(p,out/'result.dmd')
        check('reload',revision(store.open(out/'result.dmd'))==revision(p))
        w.document.undo_stack.undo()
        check('anchor_undo',revision(p)==before)
        w.document.undo_stack.redo()
        check('anchor_redo',len(p.physical_world.objects)==3)
        p=load('Manual')
        for mode in ('Relative move','Rotate'):
            w.selection.set_selection(('sample',))
            w.show_xyz()
            d=w.structural_elements_dialog
            d.mode.setCurrentText(mode)
            if mode=='Rotate':d.axis.setCurrentText('X')
            else:d.fields[0].setValue(8)
            d.preview()
            check(mode,d.accept_button.isEnabled(),d.status.text())
            click(d.accept_button)
        ref,record=generate_replica(Path(args.save_as))
        check('map',record['generated']>0)
        w.document.undo_stack.setClean()
        w.document.replace_project(ref)
        w.selection.set_selection((ref.physical_world.objects[0].id,))
        w.show_xyz()
        d=w.structural_elements_dialog
        d.preview()
        check('extraction',view._generation_preview and not d.accept_button.isVisible(),d.status.text())
        capture_activity(w,out,'G')
        d.reject()
        checks['status']='PASS'
    except Exception:
        checks.update(status='FAIL',failure=traceback.format_exc())
    finally:
        w.document.undo_stack.setClean()
        w.close()
        report.write_text(json.dumps(checks,indent=2),encoding='utf8')
    return int(checks['status']!='PASS')
