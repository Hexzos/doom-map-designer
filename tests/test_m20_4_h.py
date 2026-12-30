from copy import deepcopy
import pytest
from tests.test_fg import sample,build
from dmd.project.local_connection import Edit,stage
from dmd.project.boundary_connections import BoundaryConnectionService
from dmd.persistence import DmdProjectStore


def linear(count=2):
    p=sample()
    r,c=p.semantic_world.objects
    r.footprint=((-384,-128),(0,-128),(0,256),(-384,256))
    c.footprint=((0,0),(640,0),(640,128),(0,128))
    if count==2:
        b=deepcopy(r)
        b.id=b.name='East'
        b.footprint=tuple((x+1024,y) for x,y in b.footprint)
        p.semantic_world.objects.append(b)
    if not count:
        p.semantic_world.objects.remove(r)
    BoundaryConnectionService().refresh_project(p)
    return p


def edit(p,op,n,room='East',**kw):
    return stage(p,Edit('CORRIDOR',op,n,16,room=room,**kw))[0]


@pytest.mark.parametrize('op,n,count',[
    ('Extend',64,1),('Length',512,0),('Extend',-64,0),('Width',160,2),
    ('Height',160,2),('Move room',128,2),('Move room',-64,2),
    ('Disconnect',64,2),('Remove',0,2),('Split',320,2),('Branch',256,2),
    ('Bend',256,1),('Opening',80,2)])
@pytest.mark.parametrize('built',[True,False])
def test_local(op,n,count,built):
    p=linear(count)
    if built:build(p)
    before=deepcopy(p)
    q=edit(p,op,n)
    assert p==before and q!=p
    if not built:
        assert not q.physical_world.objects
        build(q)
    assert len(q.physical_world.openings)==(0 if op=='Remove' else count-int(op=='Disconnect'))
    if op=='Split':
        merged=edit(q,'Merge',0)
        assert len(merged.physical_world.openings)==count

from tests.test_m20_4_e import window
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QPointF,QPoint
from dmd.project.xyz import revision


def test_ui(window,tmp_path):
    w=window
    p=build(linear())
    w.document.replace_project(p)
    w.selection.select('East')
    baseline=revision(p)
    w.edit_connection_action.trigger()
    d=w.construction.active
    assert d.token,d.status.text()
    assert d.op.currentText()=='Move room'
    w.resize(1050,720)
    QTest.qWait(180)
    d.focus_preview()
    v=d.v
    pos=v.mapFromScene(QPointF(*d.handle()[0]))
    QTest.mousePress(v.viewport(),Qt.MouseButton.LeftButton,pos=pos)
    QTest.mouseMove(v.viewport(),pos+QPoint(32,0))
    QTest.mouseRelease(v.viewport(),Qt.MouseButton.LeftButton,pos=pos+QPoint(32,0))
    assert d.amount.value()>64 and d.token
    w.construction.right.hide()
    w.construction.right.show()
    QTest.qWait(120)
    assert d.token and revision(p)==baseline
    w.grab().save(str(tmp_path/'move.png'))
    d.accept_button.click()
    result=revision(p)
    assert result!=baseline and w.document.undo_stack.count()==1
    w.document.undo_stack.undo()
    assert revision(p)==baseline
    w.document.undo_stack.redo()
    assert revision(p)==result

def diagonal():
    from dmd.project.adaptive import prepare,options
    p=sample()
    r,c=p.semantic_world.objects
    return build(prepare(p,r.id,c.id,options(r,c,16)[0],16)[0])


def test_diagonal_reload(tmp_path):
    p=edit(diagonal(),'Opening',48,room='ROOM',opening_height=96)
    path=tmp_path/'diagonal.dmd'
    store=DmdProjectStore()
    store.save_as(p,path)
    assert store.open(path).physical_world==p.physical_world


def test_obstacle():
    from dmd.project.physical_editing import create_manual_block
    p=build(linear())
    p.physical_world.objects.append(create_manual_block('Pillar',(1040,0,0,1104,64,64)))
    original=deepcopy(p)
    with pytest.raises(ValueError):
        edit(p,'Move room',128)
    assert p==original


def test_branch_identity():
    p=linear()
    assert edit(p,'Branch',256).semantic_world.objects[-1].id==edit(p,'Branch',256).semantic_world.objects[-1].id
