from dataclasses import replace
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tests.test_m20_1 import first,editor,launch,serialize_project,deserialize_project
from dmd.gui.commands.vertical import (Module,levels,ports,caps,group,geo,box,SHAFTS,FLIGHTS,plan,create_manual_block)


@pytest.mark.parametrize('kind',SHAFTS)
@pytest.mark.parametrize('sign',[-1,1])
def test_shaft(kind,sign):
    p,_,_,_,key=first()
    a=next(v for v in caps(p,key,(96,96),16) if v.sign==sign)
    old=serialize_project(p)
    q,_,_,_,last=levels(p,16,Module(),a,kind,320)
    assert serialize_project(p)==old
    q=deserialize_project(serialize_project(q))
    assert len(q.physical_world.brushes())==22
    assert len(list(ports(q,last,(64,112),16)))==4
    assert next(v for v in caps(q,key,a.clear,16) if v.sign==sign).state=='OCCUPIED'
    with pytest.raises(ValueError):levels(q,16,Module(),a,kind,320)
    z=sorted((a.point[2]-sign*16,a.point[2]+sign*160))
    void=box(96,96,*z[:1],192,192,z[1])
    assert all(not geo.intersects(br,void) for br in q.physical_world.brushes())
    assert all(a.surfaces==b.surfaces for a,b in zip(group(p,key).brushes[2:],group(q,key).brushes[5:]))


@pytest.mark.parametrize('kind',FLIGHTS)
@pytest.mark.parametrize('label',['+X','-X','+Y','-Y'])
def test_flight(kind,label):
    p,_,_,_,key=first()
    a=next(v for v in ports(p,key,(64,112),16) if v.label==label)
    rise=128*a.sign
    q,_,_,_,last=levels(p,16,Module(),a,kind,rise)
    q=deserialize_project(serialize_project(q))
    assert next(o for o in q.semantic_world.objects if o.id==group(q,last).semantic_object_id).base_z==rise
    assert len(list(ports(q,last,a.clear,16)))==3
    assert all(len(geo.vertices(br))>=4 for br in q.physical_world.brushes())
    assert len(p.physical_world.brushes())==6


def test_deck_and_chain():
    p,_,_,_,key=first()
    p.add_deck(replace(p.decks[0],id='upper',name='Upper'))
    a=list(caps(p,key,(96,96),16))[1]
    q,_,_,_,last=levels(p,16,Module(),a,SHAFTS[0],320,deck='upper')
    b=next(ports(q,last,(64,112),16))
    assert b.deck=='upper'
    r=plan(q,16,Module(),b.deck,None,b)[0]
    assert len(r.physical_world.objects)==5


def test_guards():
    p,_,_,_,key=first()
    a=next(ports(p,key,(64,112),16))
    for br in [replace(a,clear=(64,64)),replace(a,owner='gone')]:
        with pytest.raises(ValueError):levels(p,16,Module(),br,'Straight stair',128)
    for run in (64,129,144):
        with pytest.raises(ValueError):levels(p,16,Module(),a,'Straight ramp',128,run)
    cap=list(caps(p,key,(256,256),16))[1]
    assert cap.state=='INSUFFICIENT_CLEARANCE'
    with pytest.raises(ValueError):levels(p,16,Module(),cap,SHAFTS[0],320)
    p.physical_world.objects.append(create_manual_block('block',(112,112,224,160,160,256)))
    with pytest.raises(ValueError):levels(p,16,Module(),list(caps(p,key,(96,96),16))[1],SHAFTS[0],320)


def test_vertical_ui(editor,tmp_path):
    w=editor
    w.grid.set_value(16)
    w.document.replace_project(first()[0])
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText('Orbital')
    v.frame_project()
    QTest.qWait(150)
    d=launch(w,'Attach module')
    QTest.qWait(100)
    p=w.document.project
    hit=next(v._project((x,y,0)).toPoint() for x in (96,144,192,64) for y in (96,144,192,64)
             if v._exact_hit(v._project((x,y,0)),unique=True))
    QTest.mouseClick(v,Qt.LeftButton,pos=hit)
    assert d.available,d.status.text()
    rect=next(r for a,r in d.markers() if a.label=='+Z')
    QTest.mouseClick(v,Qt.LeftButton,pos=rect.center().toPoint())
    assert d.token,d.status.text()
    token=d.token
    d.frame_preview()
    v._orbit(4,0)
    QTest.qWait(100)
    assert d.token is token
    w.grab().save(str(tmp_path/'shaft.png'))
    d.spacing.setValue(384)
    d.preview()
    assert d.token!=token
    stack=w.document.undo_stack
    before=serialize_project(p)
    d.accept_button.click()
    after=serialize_project(p)
    assert before!=after
    stack.undo()
    assert serialize_project(p)==before
    stack.redo()
    assert serialize_project(p)==after
    d=launch(w,'Attach module')
    d.owner=p.physical_world.objects[0].id
    d.side='+X'
    d.level.setCurrentText('L stair')
    d.preview()
    assert d.token,d.status.text()
    d.frame_preview()
    QTest.qWait(100)
    w.grab().save(str(tmp_path/'stairs.png'))
    w.document.notify_content_changed()
    assert not d.token
    d.reject()
    assert len(p.physical_world.brushes())==22


def test_protection_and_atomic_failure(editor,monkeypatch):
    from dmd.project.physical_commit import PhysicalCommitService, CommitScope
    from dmd.gui.commands.physical_commands import GeneratePhysicalGeometryCommand
    w=editor
    w.grid.set_value(16)
    p=w.document.project
    d=launch(w,'Attach module')
    d.owner=p.physical_world.objects[0].id
    d.side='+Z'
    d.level.setCurrentText('Vertical shaft')
    d.preview()
    assert d.token,d.status.text()
    before=serialize_project(p)
    count=w.document.undo_stack.count()
    def fail(*args):
        raise ValueError('Injected failure')
    monkeypatch.setattr(GeneratePhysicalGeometryCommand,'from_prepared',fail)
    d.commit()
    assert 'Injected failure' in d.status.text()
    assert serialize_project(p)==before and w.document.undo_stack.count()==count
    d.reject()
    a=list(caps(p,d.owner,(96,96),16))[1]
    q=levels(p,16,Module(),a,SHAFTS[0],320)[0]
    service=PhysicalCommitService()
    proposal=service.propose(q,scope=CommitScope.READY_OBJECTS)
    saved=serialize_project(q)
    if proposal.can_commit:
        with pytest.raises(ValueError):service.commit(q,proposal)
    assert serialize_project(q)==saved
