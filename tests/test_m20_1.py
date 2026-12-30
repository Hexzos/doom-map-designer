import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tests.test_post_m19_3_construction import editor,launch
from dmd.persistence import serialize_project,deserialize_project
from dmd.project.model import DMDProject
from dmd.gui.commands.attach import Module,plan,ports,ROUTES


def first(m=Module()):
    return plan(DMDProject.new('First'),16,m,'default',(0,0,0))


@pytest.mark.parametrize('side',['+X','-X','+Y','-Y'])
@pytest.mark.parametrize('route',list(ROUTES))
def test_attach(route,side):
    p,_,_,_,key=first()
    before=serialize_project(p)
    port=next(a for a in ports(p,key,(64,112),16) if a.label==side)
    q,_,_,frame,last=plan(p,16,Module(320,256),port.deck,None,port,route,run=192 if route.startswith("U ") else 128,rotation=90)
    assert serialize_project(p)==before
    assert len(q.physical_world.objects)==1+2*len(ROUTES[route])
    reopened=deserialize_project(serialize_project(q))
    assert port not in ports(reopened,key,port.clear,16)
    assert list(ports(reopened,last,port.clear,16))


@pytest.mark.parametrize('m',[Module(320,288,bevel=64),Module(320,288,bevel=64,facets=2),Module(1024,768,384)])
def test_shape(m):
    assert first(m)[3]==first(m)[3]


@pytest.mark.parametrize('m',[Module(0),Module(129),Module(4096),Module(bevel=256)])
def test_limits(m):
    with pytest.raises(ValueError):first(m)


def test_view(editor,tmp_path):
    w=editor
    w.document.replace_project(DMDProject.new('Test'))
    w.grid.set_value(16)
    d=launch(w,'Parametric room')
    d.dims[0].setValue(320)
    QTest.qWait(300)
    assert d.token,d.status.text()
    assert not w.document.project.decks
    d.accept_button.click()
    p=w.document.project
    assert len(p.physical_world.objects)==1,d.status.text()
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText('Orbital')
    v.frame_project()
    QTest.qWait(200)
    d=launch(w,'Attach module')
    QTest.qWait(100)
    QTest.mouseClick(v,Qt.LeftButton,pos=v._project((176,144,176)).toPoint())
    assert d.available,d.status.text()
    w.grab().save(str(tmp_path/'ports.png'))
    rect=next(r for a,r in d.markers() if a.label=='+X')
    QTest.mouseClick(v,Qt.LeftButton,pos=rect.center().toPoint())
    assert d.token,d.status.text()
    QTest.qWait(150)
    w.grab().save(str(tmp_path/'preview.png'))
    assert len(p.physical_world.objects)==1
    d.accept_button.click()
    assert len(w.document.project.physical_world.objects)==3,d.status.text()
    w.document.undo_stack.undo()
    assert len(w.document.project.physical_world.objects)==1
    w.document.undo_stack.redo()
    assert len(w.document.project.physical_world.objects)==3
    launch(w,'Parametric room').reject()
    assert v.attach_tool is None
