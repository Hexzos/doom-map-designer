from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication
from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.generative.contracts import SemanticScope, GeneratedCandidate
from dmd.core.generative.spatial import SpatialQueries, ConstraintState
from dmd.core.geometry import create_box_brush
from dmd.project.structural_elements import StructuralElements
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.model import PhysicalObject
from dmd.gui.generative_controller import GenerationController
from dmd.gui.documents.controller import DocumentController
from dmd.gui.snapping.service import GridService
from dmd.persistence import serialize_project, deserialize_project

support=runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))


def registry():
    r=GeneratorRegistry();r.register(StructuralElements());return r


def request(p,source='room:r'):
    owner=p.semantic_world.get(source)
    return dict(scope=SemanticScope.SELECTED,deck_id=owner.deck_id,source_ids=(source,))


def proposal(p,values=None,source='room:r',reservations=None,seed=0):
    s=GenerationPreviewSession(registry())
    g=s.generate(p,'dmd.structural_elements','1.0.0',values or {},grid_step=16,seed=seed,
        connector_reservations=reservations,**request(p,source))
    return s,g


@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])


@pytest.mark.parametrize('values,count',[
    ({},1),({'element':'BEAM','width':128,'height':16,'z':112,'anchor':'CEILING'},1),
    ({'element':'BEAM','axis':'Y','width':128,'height':16,'z':112,'anchor':'CEILING'},1),
    ({'element':'FRAME','width':128,'height':96},3),
    ({'element':'FRAME','axis':'Y','width':128,'height':96},3),
    ({'anchor':'FREE','z':32},1)])
def test_valid_primitives_deterministic_immutable(values,count):
    p=support['scenario']('F01').project;before=deepcopy(p)
    s,g=proposal(p,values);assert s.prepare_preview(g.id,p,grid_step=16),s.lifecycle.state(g.id)
    _,again=proposal(p,values,seed=91)
    assert g.result.candidates==again.result.candidates
    assert len(g.result.candidates)==count and p==before
    for c in g.result.candidates:
        assert len(c.to_brush().planes)==6
        assert all(x.material=='textures/common/caulk' for x in c.to_brush().surfaces)
    s.cancel(g.id);assert s.preview_frame is None and p==before


@pytest.mark.parametrize('values',[
    {'width':0},{'height':-1},{'width':float('nan')},{'width':True},
    {'x':3},{'x':512},{'z':16},{'anchor':'CEILING'},
    {'element':'FRAME','width':32},{'element':'FRAME','height':16},
    {'element':'FRAME','width':128,'anchor':'FREE'},
    {'material':'bad\nmaterial'},{'axis':'Z'},{'anchor':'unknown'}])
def test_rejected_parameters_geometry_and_support(values):
    p=support['scenario']('F01').project;before=deepcopy(p)
    s,g=proposal(p,values)
    assert not s.prepare_preview(g.id,p,grid_step=16)
    assert p==before


@pytest.mark.parametrize('anchor,values',[
    ('WALL_X_MIN',{'x':16}),('WALL_X_MAX',{'x':480}),
    ('WALL_Y_MIN',{'y':16}),('WALL_Y_MAX',{'y':480})])
def test_wall_contact_uses_geometry_not_names(anchor,values):
    p=support['scenario']('F01').project
    # F01 has thickness 8: use grid8 and actual interior faces 8 / 504.
    for k in values:values[k]=8 if values[k]==16 else 488
    s=GenerationPreviewSession(registry())
    g=s.generate(p,'dmd.structural_elements','1.0.0',dict(values,anchor=anchor),grid_step=8,**request(p))
    assert s.prepare_preview(g.id,p,grid_step=8),s.lifecycle.state(g.id)


def test_obstacle_and_incomplete_support():
    p=support['scenario']('F01').project
    p.physical_world.objects.append(PhysicalObject('manual','arbitrary','BRUSH_GROUP',(create_box_brush(64,64,16,80,80,32),),None))
    s,g=proposal(p);assert not s.prepare_preview(g.id,p,grid_step=16)
    p=support['scenario']('F01').project
    group=p.physical_world.objects[0];group.brushes=group.brushes[1:]
    s,g=proposal(p);assert not s.prepare_preview(g.id,p,grid_step=16)


def test_forged_partial_assembly_rejected_independently():
    p=support['scenario']('F01').project;s,g=proposal(p,{'element':'FRAME','width':128,'height':96})
    forged=replace(g.result,candidates=g.result.candidates[:1])
    bad=s.lifecycle.create(forged,g.origin)
    assert not s.prepare_preview(bad.id,p,grid_step=16)


def test_atomic_accept_reload_regeneration_and_undo(app):
    p=support['scenario']('F01').project
    doc=DocumentController(SimpleNamespace(autosave_interval=lambda:3600));doc.autosave_timer.stop();doc.replace_project(p)
    c=GenerationController(doc,registry(),GridService(16))
    before=serialize_project(p)
    g=c.generate('dmd.structural_elements','1.0.0',{'element':'FRAME','width':128,'height':96},**request(p))
    assert c.preview(g.id) and serialize_project(p)==before and doc.undo_stack.count()==0
    result=c.accept(g.id);accepted=serialize_project(p)
    assert result.brush_count==3 and doc.undo_stack.count()==1
    assert serialize_project(deserialize_project(accepted))==accepted
    original=deepcopy(p.physical_world.objects[0])
    doc.undo_stack.undo();assert serialize_project(p)==before
    doc.undo_stack.redo();assert serialize_project(p)==accepted
    regenerated=c.regenerate_selected(result.physical_ids)
    assert c.preview(regenerated.id)
    c.accept(regenerated.id)
    assert p.physical_world.objects[0]==original
    assert sum(len(o.brushes) for o in p.physical_world.objects)==9


def test_support_mutation_stales_preserves_redo(app):
    p=support['scenario']('F01').project
    doc=DocumentController(SimpleNamespace(autosave_interval=lambda:3600));doc.autosave_timer.stop();doc.replace_project(p)
    c=GenerationController(doc,registry(),GridService(16))
    g=c.generate('dmd.structural_elements','1.0.0',{},**request(p));c.accept(g.id);doc.undo_stack.undo()
    g=c.generate('dmd.structural_elements','1.0.0',{},**request(p));assert c.preview(g.id)
    p.physical_world.objects[0].brushes=p.physical_world.objects[0].brushes[1:]
    before=deepcopy(p)
    with pytest.raises(ValueError):c.accept(g.id)
    assert p==before and doc.undo_stack.canRedo()


def test_real_opening_and_missing_intention_block():
    p=support['scenario']('F03').project
    opening=p.physical_world.openings[0];bounds=opening['bounds']
    values=dict(x=float(bounds[0]),y=float(bounds[1]),z=float(bounds[2]),width=16.,depth=16.,height=16.,anchor='FREE')
    source=opening['source_semantic_id']
    s,g=proposal(p,values,source)
    assert not s.prepare_preview(g.id,p,grid_step=16)
    assert any('OPENING' in d.code for d in g.result.diagnostics)
    p=support['scenario']('F01').project
    p.semantic_world.relationships.append({'kind':'OPENING_BOUNDARY','source_id':'room:r','target_id':'missing'})
    s,g=proposal(p);assert not s.prepare_preview(g.id,p,grid_step=16)
    assert any(d.code=='STRUCTURAL_OPENING_UNRESOLVED' for d in g.result.diagnostics)


def test_supplied_reservation_and_other_deck_obstacle():
    from dmd.core.connector_placement import ConnectorReservation,PlannedConnectorType
    from dmd.core.deck_import import LayoutBounds2D
    p=support['scenario']('F01').project
    reservation=ConnectorReservation('reserved',PlannedConnectorType.LIFT_SHAFT,LayoutBounds2D(64,80,64,80),0,128,'a','b','COMMITTED')
    s,g=proposal(p,reservations=(reservation,));assert not s.prepare_preview(g.id,p,grid_step=16,connector_reservations=(reservation,))
    from dmd.core.generative.contracts import ValidationState
    _,valid=proposal(p)
    forged=replace(g.result,validation=ValidationState.VALID,candidates=valid.result.candidates)
    bad=s.lifecycle.create(forged,g.origin)
    assert not s.prepare_preview(bad.id,p,grid_step=16,connector_reservations=(reservation,))
    s,g=proposal(p,reservations=());assert s.prepare_preview(g.id,p,grid_step=16,connector_reservations=())
    p.physical_world.objects.append(PhysicalObject('other','Other deck','BRUSH_GROUP',(create_box_brush(64,64,32,80,80,48),),None,properties={'deck_id':'another'}))
    s,g=proposal(p);assert not s.prepare_preview(g.id,p,grid_step=16)


def test_partial_support_not_certified_by_bounds():
    p=support['scenario']('F01').project
    floor=p.physical_world.objects[0]
    floor.brushes=(create_box_brush(64,64,-8,72,80,0),)+floor.brushes[1:]
    s,g=proposal(p);assert not s.prepare_preview(g.id,p,grid_step=16)
    assert any('SUPPORT_INSUFFICIENT' in d.message for d in g.result.diagnostics)


def test_failure_before_push_preserves_world_and_redo(app,monkeypatch):
    from dmd.project.physical_commit import PhysicalCommitService
    p=support['scenario']('F01').project
    doc=DocumentController(SimpleNamespace(autosave_interval=lambda:3600));doc.autosave_timer.stop();doc.replace_project(p)
    c=GenerationController(doc,registry(),GridService(16))
    g=c.generate('dmd.structural_elements','1.0.0',{},**request(p));c.accept(g.id);doc.undo_stack.undo()
    g=c.generate('dmd.structural_elements','1.0.0',{},**request(p));assert c.preview(g.id)
    before=deepcopy(p)
    def fail(*args):raise ValueError('injected preparation failure')
    monkeypatch.setattr(PhysicalCommitService,'commit',fail)
    with pytest.raises(ValueError,match='injected'):c.accept(g.id)
    assert p==before and doc.undo_stack.canRedo()
