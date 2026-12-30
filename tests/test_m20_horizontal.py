"""M20.1 refinement. Never write historical fixtures."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tests.test_m20_1 import first, editor, launch, DMDProject, serialize_project, deserialize_project
from dmd.gui.commands.attach import Module, plan, ports


def side(p,k,label):
    return next(a for a in ports(p,k,(64,112),16) if a.label==label)


@pytest.mark.parametrize("facets",[1,2])
@pytest.mark.parametrize("label",["+X","-X","+Y","-Y"])
def test_shaped(facets,label):
    p,_,_,_,k=first()
    a=side(p,k,label)
    q,_,_,_,last=plan(p,16,Module(320,288,bevel=64,facets=facets),a.deck,None,a)
    q=deserialize_project(serialize_project(q))
    assert len(list(ports(q,last,a.clear,16)))==3
    b=side(q,last,label)
    r=plan(q,16,Module(),a.deck,None,b)[0]
    assert len(list(ports(r,last,a.clear,16)))==2
    assert not list(ports(q,last,(256,192),16))


@pytest.mark.parametrize("route,xy,label",[("L left",(352,512),"-Y"),("Offset",(864,288),"-X"),("Detour",(1440,0),"-X")])
def test_fixed(route,xy,label):
    p,_,_,_,k=first()
    q,_,_,_,last=plan(p,16,Module(),"default",(*xy,0))
    before=serialize_project(q)
    a=side(q,k,"+X")
    b=side(q,last,label)
    r=plan(q,16,Module(),a.deck,None,a,route,end_port=b)[0]
    assert serialize_project(q)==before
    assert r.semantic_world.objects[:2]==q.semantic_world.objects
    assert b not in ports(r,last,a.clear,16)


@pytest.mark.parametrize("grid",[8,16])
def test_ranges(grid):
    p,_,_,_,k=plan(DMDProject.new("Grid"),grid,Module(256,256,128,grid),"default",(0,0,0))
    a=next(ports(p,k,(64,112),grid))
    with pytest.raises(ValueError):plan(p,grid,Module(),a.deck,None,a,run=31)
    with pytest.raises(ValueError):plan(p,grid,Module(),a.deck,None,a,"Diagonal left",run=64)
    with pytest.raises(ValueError):plan(p,grid,Module(wall=72),a.deck,None,a)


def test_badges(editor,tmp_path):
    w=editor
    w.grid.set_value(16)
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText("Orbital")
    v.frame_project()
    p=w.document.project
    d=launch(w,"Attach module")
    d.owner=p.physical_world.objects[0].id
    d.side="+X"
    d.route.setCurrentText("L left")
    d.preview()
    assert d.token,d.status.text()
    d.frame_preview()
    QTest.qWait(120)
    before=serialize_project(p)
    name,rect,field=next(b for b in d.badges() if b[0]=="Bend 1")
    QTest.mouseClick(v,Qt.LeftButton,pos=rect.center().toPoint())
    assert "Bend 1" in d.component.text()
    frame=d.token[1]
    field.setValue(192)
    d.preview()
    assert d.token and frame!=d.token[1]
    QTest.qWait(100)
    w.grab().save(str(tmp_path/"bend.png"))
    field.setValue(129)
    d.preview()
    assert not d.token and not d.accept_button.isEnabled()
    assert serialize_project(p)==before
    w.grid.set_value(8)
    assert not d.token
    d.reject()
    assert v.attach_tool is None


def test_two_picks(editor,tmp_path):
    w=editor
    w.grid.set_value(16)
    p,_,_,_,key=first()
    p,_,_,_,last=plan(p,16,Module(),"default",(864,288,0))
    w.document.replace_project(p)
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText("Orbital")
    v.frame_project()
    d=launch(w,"Attach module")
    d.existing.setCurrentIndex(1)
    d.route.setCurrentText("Offset")
    QTest.qWait(120)
    for centre,label in [((144,144,176),"+X"),((1008,432,176),"-X")]:
        QTest.mouseClick(v,Qt.LeftButton,pos=v._project(centre).toPoint())
        assert d.available,d.status.text()
        rect=next(r for a,r in d.markers() if a.label==label)
        QTest.mouseClick(v,Qt.LeftButton,pos=rect.center().toPoint())
    assert d.token,d.status.text()
    d.frame_preview()
    QTest.qWait(100)
    w.grab().save(str(tmp_path/"fixed.png"))
    d.accept_button.click()
    assert len(w.document.project.physical_world.objects)==7
    w.document.undo_stack.undo()
    assert len(w.document.project.physical_world.objects)==2
    w.document.undo_stack.redo()
    assert len(w.document.project.physical_world.objects)==7


def test_u_collision():
    p,_,_,_,k=first()
    a=side(p,k,"+X")
    with pytest.raises(ValueError,match="Existing physical"):
        plan(p,16,Module(320,256),a.deck,None,a,"U left",rotation=90)
