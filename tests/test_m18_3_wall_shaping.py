"""Wall contracts, cardinal projections and existing transition preservation."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.generative.contracts import SemanticScope
from dmd.core.geometry import Brush,create_box_brush
from dmd.project.wall_shaping import WallShaping,selected_wall
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.structural_replacement import structural_target,is_wall_role
from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.model import PhysicalObject
from dmd.gui.documents.controller import DocumentController
from dmd.gui.generative_controller import GenerationController
from dmd.gui.snapping.service import GridService
from dmd.persistence import serialize_project,deserialize_project

support=runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))


@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])


def selection(p,wall=0,owner='room:r'):
    obj=next(o for o in p.physical_world.objects if o.semantic_object_id==owner and not o.properties.get('generation'))
    ids=[bid for bid,role in zip(obj.properties['brush_ids'],obj.properties['brush_roles']) if is_wall_role(role)]
    return obj.id,ids[wall]


def request(p,t):
    group,_,_=structural_target(p,t);owner=p.semantic_world.get(group.semantic_object_id)
    return dict(scope=SemanticScope.SELECTED,deck_id=owner.deck_id,source_ids=(owner.id,),structural_selection=t)


def make_session(p,t,values=None,grid=8,seed=0,reservations=None):
    r=GeneratorRegistry();r.register(WallShaping());s=GenerationPreviewSession(r)
    g=s.generate(p,'dmd.wall_shaping','1.0.0',values or {},grid_step=grid,seed=seed,
                 connector_reservations=reservations,**request(p,t))
    return s,g


def controller(p,grid=8):
    doc=DocumentController(SimpleNamespace(autosave_interval=lambda:3600));doc.autosave_timer.stop();doc.replace_project(p)
    r=GeneratorRegistry();r.register(WallShaping())
    return doc,GenerationController(doc,r,GridService(grid))


@pytest.mark.parametrize('wall',range(4))
def test_cardinal_projection_and_determinism(wall):
    p=support['scenario']('F01').project;before=deepcopy(p);t=selection(p,wall)
    s,g=make_session(p,t);assert s.prepare_preview(g.id,p,grid_step=8),s.lifecycle.state(g.id)
    _,_,face=selected_wall(g.origin)
    assert (face.axis,face.sign)==[(0,1),(0,-1),(1,1),(1,-1)][wall]
    _,again=make_session(p,t,seed=77)
    assert g.result.candidates==again.result.candidates and g.result.diagnostics==again.result.diagnostics
    assert p==before
    s.cancel(g.id);assert s.preview_frame is None and p==before


@pytest.mark.parametrize('values',[{'depth':0},{'width':-1},{'depth':1025},{'offset_horizontal':512},{'height':1024},{'offset_vertical':3},{'offset_horizontal':0}])
def test_invalid_geometry_or_parameters(values):
    p=support['scenario']('F01').project;before=deepcopy(p)
    s,g=make_session(p,selection(p),values)
    assert not s.prepare_preview(g.id,p,grid_step=8)
    assert p==before


@pytest.mark.parametrize('problem',['manual','transformed','missing','degenerate','box_array','wrong_owner','budget','wrong_role'])
def test_selection_rejects_unsupported(problem):
    p=support['scenario']('F01').project;t=selection(p);group=p.physical_world.objects[0]
    if problem=='manual':group.properties['provenance']='MANUAL_PHYSICAL'
    if problem=='transformed':group.properties['physical_group_transform_revision']=1
    if problem=='missing':t=(t[0],'absent')
    if problem=='degenerate':group.brushes=group.brushes[:2]+(Brush([]),)+group.brushes[3:]
    if problem=='box_array':group.properties['generation']={'proposal_id':'array'}
    if problem=='wrong_owner':p.semantic_world.objects[0].kind='SOLID'
    if problem=='budget':group.brushes=group.brushes+(group.brushes[0],)*122
    if problem=='wrong_role':group.properties['brush_roles'][2]='Wall display name'
    with pytest.raises(ValueError):make_session(p,t)


def test_manual_obstacle_and_off_grid():
    p=support['scenario']('F01').project;t=selection(p)
    s,g=make_session(p,t,grid=16);assert not s.prepare_preview(g.id,p,grid_step=16)
    p.physical_world.objects.append(PhysicalObject('manual:block','Obstacle','BRUSH_GROUP',(create_box_brush(8,32,32,24,96,64),),properties={'provenance':'MANUAL_PHYSICAL'}))
    s,g=make_session(p,t);assert not s.prepare_preview(g.id,p,grid_step=8)
    assert any(d.code=='PHYSICAL_COLLISION' for d in g.result.diagnostics)


@pytest.mark.parametrize('change',['surface','opening','relationship','sibling','deck'])
def test_accept_stale_preserves_redo(app,change):
    p=support['scenario']('F01').project;doc,c=controller(p);t=selection(p)
    g=c.generate('dmd.wall_shaping','1.0.0',{},**request(p,t));c.accept(g.id);doc.undo_stack.undo()
    g=c.generate('dmd.wall_shaping','1.0.0',{},**request(p,t));assert c.preview(g.id)
    obj=p.physical_world.objects[0]
    if change=='surface':obj.brushes[2].surfaces[0]=replace(obj.brushes[2].surfaces[0],shift_v=13)
    if change=='opening':p.physical_world.openings.append({'id':'new-intent'})
    if change=='relationship':p.semantic_world.relationships.append({'kind':'OPENING_BOUNDARY','source_id':'room:r','target_id':'unknown'})
    if change=='sibling':obj.brushes[3].surfaces[0]=replace(obj.brushes[3].surfaces[0],shift_v=13)
    if change=='deck':p.semantic_world.objects[0].deck_id='unknown'
    before=deepcopy(p)
    with pytest.raises((ValueError,KeyError)):c.accept(g.id)
    assert p==before and doc.undo_stack.canRedo();doc.undo_stack.clear()


def test_failure_during_preparation_and_preview_snapshot(app,monkeypatch):
    p=support['scenario']('F01').project;doc,c=controller(p);t=selection(p);before=deepcopy(p)
    g=c.generate('dmd.wall_shaping','1.0.0',{},**request(p,t));assert c.preview(g.id)
    def fail(*args):raise RuntimeError('injected')
    monkeypatch.setattr(PhysicalCommitService,'commit',fail)
    with pytest.raises(RuntimeError,match='injected'):c.accept(g.id)
    assert p==before and doc.undo_stack.count()==0
    frozen=g.origin.constraints.read();p.physical_world.objects[0].properties['name']='edit'
    assert g.origin.constraints.read()==frozen


@pytest.mark.parametrize('wall,values',[(1,{'offset_horizontal':16.,'offset_vertical':32.,'width':16.,'height':32.,'depth':16.}),
                                     (3,{'offset_horizontal':8.,'offset_vertical':0.,'width':32.,'height':16.,'depth':16.})])
def test_transition_side_panel_and_lintel(app,wall,values):
    p=support['scenario']('F03').project;t=selection(p,wall,'semantic:room-a');doc,c=controller(p,16)
    # Non-default surface data must survive unchanged on originals and parallel faces.
    group,index,_=structural_target(p,t)
    group.brushes[index].surfaces=[replace(s,shift_u=17,rotation=90) for s in group.brushes[index].surfaces]
    before=deepcopy(p)
    g=c.generate('dmd.wall_shaping','1.0.0',values,**request(p,t));assert c.preview(g.id),c.session.lifecycle.state(g.id)
    assert p==before and serialize_project(p)==serialize_project(before)
    c.accept(g.id);after=deepcopy(p)
    assert p.physical_world.openings==before.physical_world.openings and len(p.physical_world.openings)==2
    assert p.semantic_world==before.semantic_world and p.imports==before.imports
    for original in before.physical_world.objects:
        current=next(o for o in p.physical_world.objects if o.id==original.id)
        if original.id!=t[0]:assert current==original
        else:
            assert current.brushes[:index+1]==original.brushes[:index+1]
            assert current.brushes[index+2:]==original.brushes[index+1:]
            assert all(s.shift_u==17 and s.rotation==90 for s in current.brushes[index+1].surfaces)
            assert current.properties['brush_roles'][index:index+2]==[group.properties['brush_roles'][index]]*2
    restored=deserialize_project(serialize_project(p));assert serialize_project(restored)==serialize_project(p)
    doc.undo_stack.undo();assert p==before
    doc.undo_stack.redo();assert p==after;doc.undo_stack.clear()


def test_opening_intent_missing_and_occupied():
    p=support['scenario']('F07').project;t=selection(p,0,'semantic:corridor-a')
    s,g=make_session(p,t,{'offset_horizontal':0.,'width':16.,'height':32.,'depth':8.},grid=8)
    assert not s.prepare_preview(g.id,p,grid_step=8)
    assert any('OPENING' in d.code for d in g.result.diagnostics)
    p.physical_world.openings.clear()
    s,g=make_session(p,t);assert not s.prepare_preview(g.id,p,grid_step=8)
    assert any('WITHOUT_PHYSICAL_VOLUME' in d.code for d in g.result.diagnostics)


def test_connector_reservations_and_known_empty():
    from dmd.core.connector_placement import ConnectorReservation,PlannedConnectorType
    from dmd.core.deck_import import LayoutBounds2D
    p=support['scenario']('F01').project;t=selection(p)
    reservations=[ConnectorReservation('reserved',PlannedConnectorType.LIFT_SHAFT,LayoutBounds2D(8,24,32,96),0,128,'a','b','COMMITTED')]
    s,g=make_session(p,t,reservations=reservations)
    assert not s.prepare_preview(g.id,p,grid_step=8,connector_reservations=reservations)
    assert any('RESERVATIONS_BLOCKED'==d.code for d in g.result.diagnostics)
    s,g=make_session(p,t,reservations=())
    assert s.prepare_preview(g.id,p,grid_step=8,connector_reservations=())


def test_wrong_deck_and_other_generated_set_preserved(app):
    p=support['scenario']('F09').project;t=selection(p);r=GeneratorRegistry();r.register(WallShaping());s=GenerationPreviewSession(r)
    args=request(p,t);args['deck_id']='other-deck'
    with pytest.raises(ValueError,match='SCOPE_MISMATCH'):s.generate(p,'dmd.wall_shaping','1.0.0',{},grid_step=8,**args)
    doc,c=controller(p);before=deepcopy(p)
    g=c.generate('dmd.wall_shaping','1.0.0',{'offset_horizontal':256},**request(p,t));assert c.preview(g.id);c.accept(g.id)
    for obj in before.physical_world.objects:
        if obj.id!=t[0]:assert obj==next(o for o in p.physical_world.objects if o.id==obj.id)
    doc.undo_stack.clear()
