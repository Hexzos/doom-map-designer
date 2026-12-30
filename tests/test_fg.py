from dmd.project.adaptive import *
from dmd.project.model import DMDProject, SemanticObject
from dmd.project import dmd_created_properties
from dmd.core.deck_region import DEFAULT_DECK

def sample():
    p=DMDProject.new("Hex")
    if not p.decks:
        p.add_deck(DEFAULT_DECK)
    for kind,pts in [('ROOM',((0,0),(384,0),(640,256),(640,512),(256,512),(0,256))),
                     ('CORRIDOR',((448,-320),(576,-320),(576,64),(448,64)))]:
        props=dmd_created_properties()
        props.update(geometry_closed=True,semantic_resolved=True,material='textures/common/caulk')
        p.semantic_world.objects.append(SemanticObject(kind,kind,kind,p.decks[0].id,footprint=pts,
            height=192,base_z=0,thickness=16,construction='HOLLOW',properties=props))
    return p

def test_hex():
    p=sample()
    r,c=p.semantic_world.objects
    opts=options(r,c,16)
    assert opts[0].solution=="Fill gap"
    staged,rec=prepare(p,r.id,c.id,opts[0],16)
    assert rec['angle']==45

from tests.test_m20_4_e import window
from PySide6.QtTest import QTest
import pytest
from dmd.project.physical_commit import PhysicalCommitService, CommitScope
from dmd.persistence import DmdProjectStore

def build(p):
    s=PhysicalCommitService()
    prop=s.propose(p,scope=CommitScope.READY_OBJECTS)
    assert prop.can_commit,prop.diagnostics
    s.commit(p,prop)
    return p

def test_ui(window,tmp_path):
    w=window
    w.document.replace_project(sample())
    w.selection.set_selection(['CORRIDOR','ROOM'])
    w.connection_action.trigger()
    d=w.construction.active
    QTest.qWait(150)
    assert d.token,d.status.text()
    d.check(True)
    w.construction.right.hide()
    QTest.qWait(50)
    w.construction.right.show()
    assert d.token
    assert d.issues.count()
    w.resize(1024,720)
    QTest.qWait(120)
    w.grab().save(str(tmp_path/'design.png'))
    assert d.token and d.accept_button.isVisible()
    d.reject()
    assert not w.document.undo_stack.count()
    w.connection_action.trigger()
    d=w.construction.active
    d.accept_button.click()
    assert w.document.undo_stack.count()==1
    w.document.undo_stack.undo()
    assert w.document.project.semantic_world.get('CORRIDOR').footprint==sample().semantic_world.get('CORRIDOR').footprint
    w.document.undo_stack.redo()
    assert not w.document.project.physical_world.objects
    w.desktop.extrude_design.click()
    panel=w.workspace.extrusion_panel
    panel.preview_button.click()
    assert panel.generate_button.isEnabled()
    panel.generate_button.click()
    assert w.document.project.physical_world.openings
    w.workspace_actions['3D'].trigger()
    w.workspace.views['3D'].frame_project()
    QTest.qWait(250)
    w.grab().save(str(tmp_path/'built.png'))

def network():
    p=sample()
    room,c=p.semantic_world.objects
    other=deepcopy(room)
    other.id=other.name='South'
    other.footprint=((320,-640),(704,-640),(704,-320),(320,-320))
    p.semantic_world.objects.append(other)
    p.semantic_world.relationships.append(dict(kind='OPENING_BOUNDARY',source_id=c.id,target_id=other.id,relationship='EXACT'))
    return p

def test_network(tmp_path):
    p=network()
    r,c,_=p.semantic_world.objects
    staged,_=prepare(p,r.id,c.id,options(r,c,16)[0],16)
    store=DmdProjectStore()
    file=tmp_path/'vector.dmd'
    store.save_as(staged,file)
    out=build(store.open(file))
    assert len(out.physical_world.openings)==2
    for brush in out.physical_world.brushes():
        assert len(set(brush.planes))==len(brush.planes)
    store.save_as(out,tmp_path/'built.dmd')
    assert store.open(tmp_path/'built.dmd').physical_world==out.physical_world

@pytest.mark.parametrize('turn',range(4))
@pytest.mark.parametrize('mirror',[1,-1])
@pytest.mark.parametrize('end,mode',[(64,'Fill gap'),(32,'Extend'),(208,'Trim'),(128,'Adapter')])
def test_orientations(turn,mirror,end,mode):
    p=sample()
    r,c=p.semantic_world.objects
    c.footprint=(*c.footprint[:2],(576,end),(448,end))
    def transform(x,y):
        x*=mirror
        for _ in range(turn):
            x,y=-y,x
        return x,y
    for obj in (r,c):
        obj.footprint=tuple(transform(*pt) for pt in obj.footprint)
    repair=options(r,c,16)[0]
    assert repair.solution==mode
    new,record=prepare(p,r.id,c.id,repair,16)
    assert new.semantic_world.get(r.id)==r
    assert dist(*record['opening_line'])==pytest.approx(64)
    assert not new.physical_world.objects

@pytest.mark.parametrize('points',[
    ((0,64),(960,64),(960,512),(0,512)),
    ((0,64),(960,64),(480,512)),
    ((0,64),(960,64),(800,512),(128,512)),
    ((0,64),(960,64),(960,384),(640,512),(0,384)),
    ((0,64),(960,64),(960,512),(640,512),(640,288),(0,288)),
    ((0,64),(960,64),(960,384),(832,512),(128,512),(0,384)),
    ((0,64),(960,64),(1024,128),(1024,384),(960,448),(0,448),(-64,384),(-64,128))])
def test_direct(points):
    p=sample()
    r,c=p.semantic_world.objects
    r.footprint=points
    choice=options(r,c,16)[0]
    assert choice.solution=='Direct'
    prepare(p,r.id,c.id,choice,16)

@pytest.mark.parametrize('case',['locked','deck','grid','offset','width','height','existing','duplicate','obstacle'])
def test_guard(case):
    p=sample()
    r,c=p.semantic_world.objects
    opt=options(r,c,16)[0]
    if case=='locked':r.properties['locked']=True
    if case=='deck':c.deck_id='other'
    if case=='existing':p.semantic_world.relationships.append(dict(kind='OPENING_BOUNDARY',source_id=c.id,target_id=r.id))
    if case=='duplicate':c.footprint=(c.footprint[0],)*4
    if case=='obstacle':
        other=deepcopy(r)
        other.id='Block'
        other.footprint=((480,80),(560,80),(560,112),(480,112))
        p.semantic_world.objects.append(other)
    before=deepcopy(p)
    with pytest.raises(ValueError):
        prepare(p,r.id,c.id,opt,16,width=63 if case=='grid' else 256 if case=='width' else 64,
                offset=112 if case=='offset' else 0,height=256 if case=='height' else 112)
    assert before==p

def test_check():
    p=sample()
    assert inspect(DMDProject.new('Empty'))==[]
    before=deepcopy(p)
    assert any(row[0]=='WARNING' for row in inspect(p))
    assert before==p
    r,c=p.semantic_world.objects
    staged,_=prepare(p,r.id,c.id,options(r,c,16)[0],16)
    assert any(row[0]=='UNCHECKED' for row in inspect(staged))
    build(staged)
    assert any(row[0]=='VALID' for row in inspect(staged))

def test_no_scan(window,monkeypatch):
    import dmd.gui.connection_inspector as ui
    def fail(*_):
        raise AssertionError('Unexpected analysis')
    monkeypatch.setattr(ui,'inspect',fail)
    w=window
    w.document.replace_project(sample())
    w.connection_action.trigger()
    d=w.construction.active
    w.selection.set_selection(['ROOM','CORRIDOR'])
    assert d.token
    w.selection.clear()
    assert not d.token
    w.desktop.extrude_design.click()
    assert w.construction.active is None
    w.workspace.extrusion_panel.preview_button.click()
    assert w.workspace.extrusion_panel.generate_button.isEnabled()

def test_stale():
    p=sample()
    r,c=p.semantic_world.objects
    staged,_=prepare(p,r.id,c.id,options(r,c,16)[0],16)
    s=PhysicalCommitService()
    prop=s.propose(staged,scope=CommitScope.READY_OBJECTS)
    staged.semantic_world.relationships[-1]['width']=32
    from dmd.project.physical_commit import ProposalStaleError
    with pytest.raises(ProposalStaleError):
        s.commit(staged,prop)
