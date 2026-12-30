import pytest
from dmd.core.geometry import create_convex_prism_brush
from dmd.gui.selection.service import ComponentRef
from dmd.project.model import DMDProject
from dmd.project.faces import Face, normal, resolve, anchored, displaced
from dmd.project.xyz import extract, revision
from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.physical_editing import create_manual_block
from dmd.persistence import DmdProjectStore


@pytest.fixture
def scene():
    p=DMDProject.new('Face tests')
    p.physical_world.objects.extend([create_manual_block('Sample',(0,0,32,32,32,64),'sample'),
        create_manual_block('Support',(64,-32,0,160,64,16),'support')])
    return p


def face(p,key,n):
    s=extract(p,[key])
    i=next(i for i,plane in enumerate(s.pieces[0].planes) if normal(plane)==n)
    return resolve(p,ComponentRef(key,s.keys[0][1],'FACE',str(i),i))


def move(p,f,value):
    return PhysicalCommitService().prepare_xyz(p,[f.selection.keys[0][1]],f.selection,
                                               dict(face=f,offset=value),8,None)[1]


@pytest.mark.parametrize('amount',[8,-8,16,-16])
def test_move(scene,amount):
    f=face(scene,'sample',(1,0,0))
    q=move(scene,f,amount)
    b=extract(q,['sample'])
    assert b.size==(32+amount,32,32)
    assert b.keys==f.selection.keys and b.pieces[0].surfaces==f.selection.pieces[0].surfaces
    assert q.physical_world.objects[1]==scene.physical_world.objects[1]


@pytest.mark.parametrize('amount',[0,-32,-40,3,float('inf')])
def test_invalid(scene,amount):
    before=revision(scene)
    with pytest.raises(ValueError):move(scene,face(scene,'sample',(0,1,0)),amount)
    assert revision(scene)==before


@pytest.mark.parametrize('reason',['opening','collision','locked','receipt','stale'])
def test_protection(scene,reason):
    a=scene.physical_world.objects[0]
    if reason=='opening':scene.physical_world.openings.append(dict(id='door',bounds=[32,0,32,56,32,64]))
    if reason=='collision':scene.physical_world.objects.append(create_manual_block('Stop',(32,0,32,56,32,64)))
    if reason=='locked':a.properties['physical_locked']=True
    if reason=='receipt':a.properties['structural_replacement']={'operation':'wall'}
    f=face(scene,'sample',(1,0,0))
    if reason=='stale':a.name='Changed'
    with pytest.raises(ValueError):move(scene,f,8)


def test_convex(scene):
    a=scene.physical_world.objects[0]
    a.brushes=(create_convex_prism_brush([(0,0),(0,64),(64,0)],32,64,'a'),)
    assert extract(move(scene,face(scene,'sample',(0,0,1)),8),['sample']).size[2]==40
    s=extract(scene,['sample'])
    i=next(i for i,p in enumerate(s.pieces[0].planes) if p.a and p.b)
    with pytest.raises(ValueError):displaced(s,Face(s,i),8)


@pytest.mark.parametrize('n,axis,angle', [((0,0,1),'Z',0),((0,0,-1),'Y',180),((-1,0,0),'Y',270)])
def test_install(scene,n,axis,angle,tmp_path):
    if n[0]:
        scene.physical_world.objects[1]=create_manual_block('Wall',(96,-32,0,112,64,96),'support')
    s=face(scene,'sample',(0,0,-1))
    t=face(scene,'support',n)
    old=revision(scene)
    q=PhysicalCommitService().prepare_anchor(scene,s,t,axis,angle,(0,0),8,None)[1]
    assert revision(scene)==old and q.physical_world.objects[:2]==scene.physical_world.objects
    copy=q.physical_world.objects[-1]
    assert copy.id not in ('support','sample') and copy.properties['anchor_origin']['degrees']==angle
    assert copy.brushes[0].surfaces==scene.physical_world.objects[0].brushes[0].surfaces
    store=DmdProjectStore()
    store.save_as(q,tmp_path/'new.dmd')
    assert revision(q)==revision(store.open(tmp_path/'new.dmd'))
    with pytest.raises(ValueError):move(q,face(q,'support',n),8)


@pytest.mark.parametrize('reason',['offset','direction','grid','occupied','opening','same'])
def test_reject_anchor(scene,reason):
    if reason=='occupied':scene.physical_world.objects.append(create_manual_block('Obstacle',(96,0,16,128,32,48)))
    if reason=='opening':scene.physical_world.openings.append(dict(id='op',bounds=[96,0,16,128,32,48]))
    s=face(scene,'sample',(0,0,-1))
    t=face(scene,'support',(0,0,1))
    with pytest.raises(ValueError):
        anchored(scene,s,s if reason=='same' else t,'X',90 if reason=='direction' else 0,
                 (dict(offset=40,grid=3).get(reason,0),0),8)
