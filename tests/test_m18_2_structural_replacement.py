from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from dmd.core.generative.contracts import GeneratedCandidate, SemanticScope
from dmd.core.geometry import Brush, Plane, SurfaceState
from dmd.core.generative.registry import GeneratorRegistry
from dmd.project.box_array import BoxArray
from dmd.project.structural_replacement import structural_target
from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.generative_context import capture_context
from dmd.gui.documents.controller import DocumentController
from dmd.gui.generative_controller import GenerationController
from dmd.gui.snapping.service import GridService

support=runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))


class ContractProbe(BoxArray):
    """Test-only candidate provider for transaction/identity tests."""


def target(p,role='FLOOR'):
    group=next(o for o in p.physical_world.objects if role in o.properties.get('brush_roles',[]))
    return group.id,group.properties['brush_ids'][group.properties['brush_roles'].index(role)]


@pytest.fixture(scope='module')
def app():return QApplication.instance() or QApplication([])


def controller(p):
    doc=DocumentController(SimpleNamespace(autosave_interval=lambda:3600));doc.autosave_timer.stop();doc.replace_project(p)
    reg=GeneratorRegistry();reg.register(ContractProbe())
    return doc,GenerationController(doc,reg,GridService(16))


def generate(ctrl,selection):
    _,_,role=structural_target(ctrl.document.project,selection)
    return ctrl.generate('dmd.box_array','1.0.0',{'rows':1,'columns':1,'offset_x':32.,'offset_y':32.,'offset_z':0. if role=='FLOOR' else 112.},
                         scope=SemanticScope.SELECTED,deck_id='deck:d',source_ids=('room:r',),structural_selection=selection)


@pytest.mark.parametrize('role',['FLOOR','CEILING'])
def test_selective_atomic_undo_and_preservation(app,role):
    p=support['scenario']('F06').project;before=deepcopy(p);selected=target(p,role)
    doc,ctrl=controller(p);g=generate(ctrl,selected)
    assert ctrl.preview(g.id) is not None
    assert p==before and doc.undo_stack.count()==0
    ctrl.accept(g.id);after=deepcopy(p)
    old,idx,_=structural_target(before,selected)
    new=next(o for o in p.physical_world.objects if o.id==old.id)
    assert new.brushes[:idx]==old.brushes[:idx] and new.brushes[idx+2:]==old.brushes[idx+1:]
    assert new.brushes[idx]==old.brushes[idx]
    assert p.physical_world.openings==before.physical_world.openings
    assert next(o for o in p.physical_world.objects if o.id=='physical:obstacle')==next(o for o in before.physical_world.objects if o.id=='physical:obstacle')
    assert new.properties['brush_roles'][idx:idx+2]==[role,role]
    assert doc.undo_stack.count()==1
    doc.undo_stack.undo();assert p==before
    doc.undo_stack.redo();assert p==after
    doc.undo_stack.clear()


@pytest.mark.parametrize('change',['brush','role','opening','manual'])
def test_stale_does_not_mutate_or_destroy_redo(app,change):
    p=support['scenario']('F01').project;doc,ctrl=controller(p);selection=target(p)
    g=generate(ctrl,selection);ctrl.accept(g.id);doc.undo_stack.undo()
    g=generate(ctrl,selection);assert ctrl.preview(g.id)
    obj=next(o for o in p.physical_world.objects if o.id==selection[0])
    if change=='brush':obj.brushes[0].surfaces[0]=replace(obj.brushes[0].surfaces[0],shift_u=8)
    if change=='role':obj.properties['brush_roles'][0]='WALL'
    if change=='opening':p.physical_world.openings.append({'id':'changed'})
    if change=='manual':obj.properties['physical_manual_divergence']=True
    before=deepcopy(p)
    with pytest.raises((ValueError,KeyError)):ctrl.accept(g.id)
    assert p==before and doc.undo_stack.canRedo()
    doc.undo_stack.clear()


def test_cancel_and_preparation_failure(app,monkeypatch):
    p=support['scenario']('F01').project;doc,ctrl=controller(p);before=deepcopy(p)
    g=generate(ctrl,target(p));assert ctrl.preview(g.id)
    def fail(*args):raise RuntimeError('injected')
    monkeypatch.setattr(PhysicalCommitService,'commit',fail)
    with pytest.raises(RuntimeError,match='injected'):ctrl.accept(g.id)
    assert p==before and doc.undo_stack.count()==0
    ctrl.cancel(g.id);assert ctrl.session.preview_frame is None and p==before


@pytest.mark.parametrize('kind',['missing','group_only','wrong_owner','manual','degenerate'])
def test_target_rejects_invalid_identity(kind):
    p=support['scenario']('F01').project;t=target(p);obj=p.physical_world.objects[0]
    if kind=='missing':t=(t[0],'missing')
    if kind=='group_only':t=(t[0],)
    if kind=='wrong_owner':p.semantic_world.objects[0].kind='SOLID'
    if kind=='manual':obj.properties['provenance']='MANUAL_PHYSICAL'
    if kind=='degenerate':obj.brushes=(Brush([]),)+obj.brushes[1:]
    with pytest.raises(ValueError):structural_target(p,t)
