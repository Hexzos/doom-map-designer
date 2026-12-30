from pathlib import Path
from copy import deepcopy
from time import perf_counter
import json
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.project.model import DMDProject
from dmd.project.physical_editing import create_manual_block
from dmd.project.xyz import extract,grid_check,validate_edit,revision
from dmd.persistence import DmdProjectStore
from dmd.core.geometry import create_convex_prism_brush



def test_replica_guidance(monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from dmd.project import brush_replica
    messages = []
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *_: ('example.map',''))
    monkeypatch.setattr(QMessageBox, 'question', lambda _,title,text: messages.append(text))
    monkeypatch.setattr(QMessageBox, 'warning', lambda _,title,text: messages.append(text))
    window = SimpleNamespace(output_panel=SimpleNamespace(write=messages.append))
    report = dict(generated=1,rejected=[],patches=0,unsupported=1,diagnostics=[])
    monkeypatch.setattr(brush_replica, 'generate_replica', lambda _: (None,report))
    MainWindow.generate_brush_replica(window)
    assert all(word in messages[0] for word in ('off grid','Rooms','UV','gameplay','Dimensions'))
    def fail(_):
        raise ValueError('parser_internal')
    monkeypatch.setattr(brush_replica,'generate_replica',fail)
    MainWindow.generate_brush_replica(window)
    assert 'parser_internal' in messages[-2] and 'parser_internal' not in messages[-1]
    assert 'Version 2' in messages[-1]


def blocks(gap=16):
    p=DMDProject.new('XYZ')
    p.physical_world.objects.extend([
        create_manual_block('Box',(0,0,0,128,16,96),'a','textures/common/caulk'),
        create_manual_block('Other',(128+gap,0,0,160+gap,16,32),'b')])
    return p


@pytest.mark.parametrize('anchor,start',[('Minimum',0),('Center',-16),('Maximum',-32)])
def test_resize(anchor,start):
    x=extract(blocks(),['a'])
    y=x.transform(x.pivot(anchor),size=(160,16,128))
    assert y.size==pytest.approx((160,16,128))
    assert y.bounds[0]==pytest.approx(start)
    assert y.pieces[0].surfaces==x.pieces[0].surfaces


@pytest.mark.parametrize('axis',list('XYZ'))
@pytest.mark.parametrize('gap',[0,32])
def test_rigid(axis,gap):
    p=blocks(gap)
    x=extract(p,['a','b','brush:a:0'])
    assert len(x.keys)==2
    pivot=x.pivot('Center')
    local,inv=x.normalize(pivot)
    assert local.transform((0,0,0),delta=inv).pieces==x.pieces
    y=x
    for i in range(4):
        y=y.transform(pivot,axis=axis,degrees=90)
        if i==0:assert y.transform(pivot,axis=axis,degrees=270).pieces==x.pieces
        if i==1:assert x.transform(pivot,axis=axis,degrees=180).pieces==y.pieces
    assert x.pieces==y.pieces


def test_subgroup():
    p=blocks()
    a,b=p.physical_world.objects
    a.brushes+=b.brushes
    p.physical_world.objects.pop()
    x=extract(p,['brush:a:1'])
    assert len(x.pieces)==1
    assert len(extract(p,['a','brush:a:1']).pieces)==2
    with pytest.raises(ValueError):extract(p,['brush:a:2'])


def test_profile():
    p=blocks()
    p.physical_world.objects[0].brushes=(create_convex_prism_brush([(0,0),(0,64),(64,0)],0,32,'a'),)
    x=extract(p,['a'])
    assert x.transform((0,0,0),degrees=90).size==pytest.approx(x.size)
    with pytest.raises(ValueError):x.transform((0,0,0),size=(8,8,8))


@pytest.mark.parametrize('size',[0,-1])
def test_nonpositive(size):
    x=extract(blocks(),['a'])
    with pytest.raises(ValueError):x.transform((0,0,0),size=(size,32,32))


def test_grid():
    a=[(1,1,1),(9,17,25)]
    b=[(2,2,2),(10,18,26)]
    assert grid_check(a,8)==('TRANSLATION_COMPATIBLE',(-1,-1,-1))
    assert grid_check(b,8)[0]=='TRANSLATION_COMPATIBLE'
    assert grid_check(a+b,8)[0]=='DIMENSIONALLY_INCOMPATIBLE'
    assert grid_check([],8)[0]=='NOT_EVALUATED'
    assert grid_check([(0,0,0),(8,8,8)],8)[0]=='GRID_ALIGNED'


def test_reject():
    p=blocks()
    x=extract(p,['a'])
    for delta in [(1,0,0),(32,0,0)]:
        with pytest.raises(ValueError):validate_edit(p,x,x.transform((0,0,0),delta=delta),8)
    p.physical_world.objects[0].properties['generation']={'receipt':True}
    x=extract(p,['a'])
    with pytest.raises(ValueError):validate_edit(p,x,x.transform((0,0,0),delta=(0,8,0)),8)


@pytest.mark.parametrize('name',['ARC','UAC','EV'])
def test_reference(name):
    path=Path('build/brush-replicas')/(name+'.dmd')
    if not path.exists():pytest.skip('Local reference unavailable')
    p=DmdProjectStore().open(path)
    x=extract(p,[o.id for o in p.physical_world.objects[:2]])
    x.verify_source(p,Path('examples/snapmap/maps')/(name+'.map'))
    assert x.normalize(x.pivot('Center'))[0].keys==x.keys
    assert revision(p)==x.version
    with pytest.raises(ValueError):x.verify_source(p,Path(__file__))
    with pytest.raises(ValueError):validate_edit(p,x,x,8)


@pytest.mark.parametrize('reference',[False,True])
def test_ui(reference,tmp_path):
    out = tmp_path
    app=QApplication.instance() or QApplication([])
    w=MainWindow(QSettings(str(out/'xyz.ini'),QSettings.Format.IniFormat))
    w.document.autosave_timer.stop()
    p=blocks()
    if reference:
        file=Path('build/brush-replicas/EV.dmd')
        if not file.exists():pytest.skip('Local reference unavailable')
        p=DmdProjectStore().open(file)
    w.document.replace_project(p)
    w.grid.set_value(8)
    w.show()
    w.workspace_actions['3D'].trigger()
    w.frame_project()
    w.selection.set_selection((p.physical_world.objects[0].id,))
    initial=revision(p)
    metrics={}
    def timed(k,fn):
        start=perf_counter()
        fn()
        metrics[k]=(perf_counter()-start)*1000
    try:
        timed('activate',w.show_xyz)
        d=w.structural_elements_dialog
        if not reference:
            d.mode.setCurrentText('Absolute position')
            d.fields[0].setValue(65)
            d.preview()
            assert not d.accept_button.isEnabled()
            d.fields[0].setValue(48)
        timed('preview',d.preview)
        assert w.workspace.views['3D']._generation_preview is not None,d.status.text()
        assert revision(p)==initial
        QTest.qWait(100)
        d.grab().save(str(out/f'xyz-{reference}.png'))
        w.workspace.views['3D'].grabFramebuffer().save(str(out/f'view-{reference}.png'))
        if reference:
            assert not d.accept_button.isVisible()
            QTest.keyClick(d,Qt.Key.Key_Escape)
            assert revision(p)==initial
            assert not w.document.undo_stack.count()
        else:
            timed('accept',lambda:QTest.mouseClick(d.accept_button,Qt.MouseButton.LeftButton))
            assert w.document.undo_stack.count()==1,d.status.text()
            assert extract(p,['a']).pivot('Center')==(48,8,48)
            assert p.physical_world.objects[1]==blocks().physical_world.objects[1]
            changed=revision(p)
            timed('undo',w.document.undo_stack.undo)
            assert revision(p)==initial
            timed('redo',w.document.undo_stack.redo)
            assert revision(p)==changed
            dest=out/'manual.dmd'
            DmdProjectStore().save_as(p,dest)
            assert DmdProjectStore().open(dest).physical_world==p.physical_world
            w.show_xyz()
            d=w.structural_elements_dialog
            w.selection.set_selection(('a','b'))
            d.mode.setCurrentText('Rotate')
            d.anchor.setCurrentText('Minimum')
            d.preview()
            assert d.accept_button.isEnabled(),d.status.text()
            w.grid.set_value(16)
            assert not d.accept_button.isEnabled()
            w.show_wall_shaping()
            assert not d.isVisible()
            w.show_xyz()
            d=w.structural_elements_dialog
            w.document.replace_project(blocks())
            assert not d.isVisible()
        (out/f'timing-{reference}.json').write_text(json.dumps(metrics))
    finally:
        w.document.undo_stack.setClean()
        w.hide()
        w.deleteLater()
        app.processEvents()
