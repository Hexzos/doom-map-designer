import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from tests.test_m20_1 import editor,launch
from dmd.gui.commands.network import Network,prefab,instantiate,disconnect,replace_passage,serialize_project,deserialize_project
from dmd.gui.commands.vertical import caps,levels,Module,plan,ports,DMDProject,group


def rooms(*positions):
    p=DMDProject.new('Network')
    ids=[]
    for xyz in positions:
        p,_,_,_,key=plan(p,16,Module(),'default',xyz)
        ids.append(key)
    return p,ids


def pair(p,i,j,label='+X',route='Straight'):
    a=next(a for a in ports(p,i,(64,112),16) if a.label==label)
    b=next(b for b in ports(p,j,(64,112),16) if b.normal==tuple(-n for n in a.normal))
    return plan(p,16,Module(),'default',None,a,route,end_port=b)[0]


def loop():
    p,(a,b,c,d,e,f)=rooms((0,0,0),(416,0,0),(416,416,0),(0,416,0),(-416,0,0),(0,-416,0))
    for start,end,label in [(a,b,'+X'),(d,c,'+X'),(a,d,'+Y'),(b,c,'+Y'),(e,a,'+X'),(f,a,'+Y')]:
        p=pair(p,start,end,label)
    return p,a


def test_cycle():
    p,k=loop()
    net=Network(deserialize_project(serialize_project(p)))
    assert not net.errors and len(net.cycles)==1 and len(net.component(k))==12
    assert len(net.adj[k])==4 and len(net.affected(k))==4
    assert k in net.branches
    # Serialization sorts independent IDs. Use construction order for the first cut.
    with pytest.raises(ValueError):disconnect(p,Network(p).affected(k)[0],16)


@pytest.mark.parametrize('route,y',[('Straight',0),('Diagonal left',64),('Diagonal right',-64)])
def test_restore(route,y):
    p,(i,j)=rooms((0,0,0),(416,y,0))
    before=serialize_project(p)
    q=deserialize_project(serialize_project(pair(p,i,j,route=route)))
    assert serialize_project(p)==before
    key=next(iter(Network(q).links))
    assert serialize_project(disconnect(q,key,16)[0])==before
    if not y:assert replace_passage(q,key,16,(96,128))[0].physical_world.objects[-1].properties['room_pair_edit']['clearance']==[96,128]
    group(q,j).name='Manual edit'
    with pytest.raises(ValueError):disconnect(q,key,16)
    q.physical_world.objects.remove(group(q,j))
    assert Network(q).errors


@pytest.mark.parametrize('kind',['Straight stair','Straight ramp','Vertical shaft'])
def test_levels(kind):
    shaft=kind=='Vertical shaft'
    p,(i,j)=rooms((0,0,0),(0,0,320) if shaft else (608,0,128))
    a,b=(list(caps(p,i,(96,96),16))[1],next(caps(p,j,(96,96),16))) if shaft else (
        next(v for v in ports(p,i,(64,112),16) if v.label=='+X'),
        next(v for v in ports(p,j,(64,112),16) if v.label=='-X'))
    q=levels(p,16,Module(),a,kind,128,end_port=b)[0]
    assert q.semantic_world==p.semantic_world
    assert len(Network(q).links)==1
    data=prefab(q,i,'Pair','Custom')
    r=instantiate(q,data,16,(2048,0,0),1,'default')[0]
    assert len(Network(r).components)==2 and not Network(r).errors
    assert len(set(o.id for o in r.physical_world.objects))==6


def test_inspector(editor,tmp_path):
    w=editor
    p,ids=rooms((0,0,0),(416,64,0))
    w.document.replace_project(p)
    w.grid.set_value(16)
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText('Orbital')
    v.frame_project()
    d=launch(w,'Attach module')
    d.existing.setCurrentIndex(1)
    d.route.setCurrentText('Diagonal left')
    d.owner=ids[0]
    d.side='+X'
    d.end=next(a for a in ports(p,ids[1],(64,112),16) if a.label=='-X')
    d.preview()
    assert d.token,d.status.text()
    QTest.mouseClick(d.accept_button,Qt.LeftButton)
    assert Network(p).links
    d=launch(w,'Networks & prefabs')
    d.text=prefab(p,ids[0],'Sector','Custom')
    d.operation.setCurrentIndex(1)
    d.origin=(0,608,0)
    d.preview()
    assert d.token,d.status.text()
    d.frame_preview()
    QTest.qWait(100)
    w.grab().save(str(tmp_path/'prefab.png'))
    before=serialize_project(p)
    QTest.mouseClick(d.accept_button,Qt.LeftButton)
    assert len(Network(p).links)==2
    w.document.undo_stack.undo()
    assert serialize_project(p)==before
    w.document.undo_stack.redo()
    assert len(Network(p).links)==2


def test_dock():
    from dmd.gui.commands.network import dock
    p,(k,)=rooms((0,0,0))
    data=prefab(p,k,'Room','Rooms')
    q=dock(p,data,16,k,'+X',1,128)[0]
    assert len(Network(q).links)==1
    with pytest.raises(ValueError):dock(q,data,16,k,'+X',1,128)
