from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import runpy
import pytest

from dmd.project.floor_ceiling import FloorCeilingShaping
from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.generative.contracts import SemanticScope
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus
from dmd.persistence import serialize_project,deserialize_project

a=runpy.run_path(str(Path(__file__).with_name('test_m18_2_structural_replacement.py')))
app=a['app'];target=a['target'];support=a['support']


def session(p,role='FLOOR',values=None):
    r=GeneratorRegistry();r.register(FloorCeilingShaping());s=GenerationPreviewSession(r)
    g=s.generate(p,'dmd.floor_ceiling','1.0.0',values or {},scope=SemanticScope.SELECTED,
                 deck_id='deck:d',grid_step=16,source_ids=('room:r',),structural_selection=target(p,role))
    return s,g


@pytest.mark.parametrize('role',['FLOOR','CEILING'])
def test_shaping_accept_persistence_exact_surfaces(app,role):
    p=support['scenario']('F06').project;t=target(p,role)
    obj,idx,_=__import__('dmd.project.structural_replacement',fromlist=['structural_target']).structural_target(p,t)
    obj.brushes[idx].surfaces=[replace(s,shift_u=17,rotation=90) for s in obj.brushes[idx].surfaces]
    before=deepcopy(p);doc,ctrl=a['controller'](p)
    ctrl.session.registry.register(FloorCeilingShaping())
    g=ctrl.generate('dmd.floor_ceiling','1.0.0',{},scope=SemanticScope.SELECTED,deck_id='deck:d',source_ids=('room:r',),structural_selection=t)
    assert ctrl.preview(g.id)
    assert serialize_project(p)==serialize_project(before)
    ctrl.accept(g.id);after=deepcopy(p)
    assert all(PlaneSolidService().analyze(b).status is not PhysicalSafetyStatus.BLOCKED for b in p.physical_world.brushes())
    restored=deserialize_project(serialize_project(p))
    assert serialize_project(restored)==serialize_project(p)
    updated=next(o for o in p.physical_world.objects if o.id==t[0])
    assert updated.brushes[idx].surfaces==before.physical_world.objects[0].brushes[idx].surfaces
    assert all(s.shift_u==17 for s in updated.brushes[idx+1].surfaces)
    doc.undo_stack.undo();assert p==before
    doc.undo_stack.redo();assert p==after
    doc.undo_stack.clear()


@pytest.mark.parametrize('values',[{'height':0},{'width':-16},{'width':65537},{'height':1025},{'offset_x':512},{'height':3},{'offset_x':0},{'width':512}])
def test_invalid_or_colliding_shape(values):
    p=support['scenario']('F01').project;before=deepcopy(p)
    s,g=session(p,values=values)
    assert not s.prepare_preview(g.id,p,grid_step=16)
    assert p==before


def test_manual_obstacle_blocks_and_determinism():
    p=support['scenario']('F06').project
    s,g=session(p,values={'offset_x':128,'offset_y':128});assert not s.prepare_preview(g.id,p,grid_step=16)
    s,g=session(p);s2,g2=session(p)
    assert g.result==g2.result
    assert s.prepare_preview(g.id,p,grid_step=16)


def test_generated_other_set_and_openings_preserved(app):
    p=support['scenario']('F09').project;doc,ctrl=a['controller'](p)
    ctrl.session.registry.register(FloorCeilingShaping());before=deepcopy(p)
    g=ctrl.generate('dmd.floor_ceiling','1.0.0',{'offset_x':256,'offset_y':256},scope=SemanticScope.SELECTED,deck_id='deck:d',source_ids=('room:r',),structural_selection=target(p))
    assert ctrl.preview(g.id);ctrl.accept(g.id)
    for old in before.physical_world.objects:
        if old.properties.get('generation'):assert next(o for o in p.physical_world.objects if o.id==old.id)==old
    assert p.physical_world.openings==before.physical_world.openings
    doc.undo_stack.clear()


def test_real_openings_remain_clear_and_unchanged(app):
    p=support['scenario']('F03').project;before=deepcopy(p);doc,ctrl=a['controller'](p)
    ctrl.session.registry.register(FloorCeilingShaping());t=target(p)
    group=next(o for o in p.physical_world.objects if o.id==t[0]);owner=p.semantic_world.get(group.semantic_object_id)
    # First source is the narrow Corridor; a small centered patch avoids wall cuts.
    g=ctrl.generate('dmd.floor_ceiling','1.0.0',{'width':16.,'depth':16.,'offset_x':32.,'offset_y':16.},
                    scope=SemanticScope.SELECTED,deck_id=owner.deck_id,source_ids=(owner.id,),structural_selection=t)
    assert ctrl.preview(g.id),ctrl.session.lifecycle.state(g.id)
    ctrl.accept(g.id);assert p.physical_world.openings==before.physical_world.openings and len(p.physical_world.openings)==2
    assert p.imports==before.imports
    assert [o.id for o in p.physical_world.objects]==[o.id for o in before.physical_world.objects]
    assert [o.generated_object_ids for o in p.semantic_world.objects]==[o.generated_object_ids for o in before.semantic_world.objects]
    doc.undo_stack.undo();assert p==before;doc.undo_stack.clear()


def test_opening_occupied_rejected():
    p=support['scenario']('F03').project
    reg=GeneratorRegistry();reg.register(FloorCeilingShaping());s=GenerationPreviewSession(reg)
    group=next(o for o in p.physical_world.objects if o.semantic_object_id=='semantic:room-a')
    bid=group.properties['brush_ids'][group.properties['brush_roles'].index('FLOOR')]
    g=s.generate(p,'dmd.floor_ceiling','1.0.0',{'offset_x':176.,'offset_y':64.,'width':16.,'depth':16.},
        scope=SemanticScope.SELECTED,deck_id='deck_1',source_ids=('semantic:room-a',),grid_step=16,structural_selection=(group.id,bid))
    assert not s.prepare_preview(g.id,p,grid_step=16)
    assert any('OPENING' in d.code for d in g.result.diagnostics)


def test_complexity_limit_explicit():
    p=support['scenario']('F01').project;t=target(p);group=p.physical_world.objects[0]
    group.brushes=group.brushes+(group.brushes[0],)*122
    with pytest.raises(ValueError,match='COMPLEXITY_LIMIT'):session(p)
