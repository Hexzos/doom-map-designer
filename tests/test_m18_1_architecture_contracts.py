"""Architecture contract acceptance using existing services, no new generator."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QUndoCommand

from dmd.core.geometry import Brush, Plane, create_box_brush
from dmd.core.generative.contracts import GeneratedCandidate, SourceReference
from dmd.core.generative.spatial import SpatialQueries, ConstraintState
from dmd.gui.documents.controller import DocumentController
from dmd.gui.generative_controller import GenerationController
from dmd.gui.snapping.service import GridService
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.physical_editing import PlaneSolidService, PhysicalSafetyStatus, PhysicalEditingService
from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.generation_regeneration import regeneration_set
from dmd.project.validation import validate_project
from dmd.persistence import DmdProjectStore, serialize_project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter

support = runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))
scenario, context, proposal = (support[n] for n in ('scenario', 'context', 'proposal'))


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize('name', tuple(support['EXPECTATIONS']))
def test_fixtures_repeat_exactly_and_have_expected_geometry(name):
    first, second = scenario(name), scenario(name)
    assert support['fingerprint'](first.project) == support['fingerprint'](second.project)
    assert first.expectation
    reports = [PlaneSolidService().analyze(b) for b in first.project.physical_world.brushes()]
    if name == 'F10': assert any(r.status is PhysicalSafetyStatus.BLOCKED for r in reports)
    else:
        validate_project(first.project)
        assert reports and all(r.status is PhysicalSafetyStatus.SAFE and len(r.metrics.vertices) >= 4 for r in reports)


def test_shell_roles_and_deck_height_are_existing_data():
    p = scenario('F04').project
    roles = p.physical_world.objects[0].properties['brush_roles']
    assert roles[:2] == ['FLOOR', 'CEILING'] and all(r.startswith('WALL') for r in roles[2:])
    p = scenario('F05').project
    assert context(p, 'room:upper').deck.read()['base_z'] == 256
    b = SpatialQueries(context(p, 'room:upper'), ProjectSpatialGeometry()).region_bounds('room:upper').value
    assert b.min_z == 256 and b.max_z == 384


@pytest.mark.parametrize('kind', ['no_planes', 'nonfinite', 'inverted', 'zero_volume'])
def test_plane_validation_not_just_aabb(kind):
    brush = create_box_brush(0,0,0,16,16,16)
    if kind == 'no_planes': brush = Brush([])
    elif kind == 'nonfinite': brush.planes[0] = Plane(float('nan'),0,0,0)
    elif kind == 'inverted':
        p = brush.planes[0]; brush.planes[0] = Plane(-p.a,-p.b,-p.c,-p.d)
    else:
        brush.planes = [Plane(p.a,p.b,p.c,0 if p.c else p.d) for p in brush.planes]
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.BLOCKED


@pytest.mark.parametrize('case', ['obstacle', 'opening', 'off_grid', 'outside_scope', 'clearance'])
def test_spatial_invariants_use_real_inventory(case):
    fixture = scenario('F07' if case == 'opening' else 'F06')
    ctx = context(fixture.project, fixture.source_id); q = SpatialQueries(ctx, ProjectSpatialGeometry())
    bounds = (128,128,0,144,144,16)
    if case == 'opening': bounds = tuple(fixture.project.physical_world.openings[0]['bounds'])
    if case == 'off_grid': bounds = (17,17,0,33,33,16)
    if case == 'outside_scope': bounds = (-32,-32,0,-16,-16,16)
    if case == 'clearance': bounds = (96,128,0,112,144,16)
    c = GeneratedCandidate.from_brush('candidate:invariant', ctx.sources, create_box_brush(*bounds))
    result = {'obstacle':q.unoccupied, 'opening':q.respects_openings, 'off_grid':q.on_grid,
              'outside_scope':q.within_scope, 'clearance':lambda c:q.clearance(c,32)}[case](c)
    assert result.state is ConstraintState.VIOLATED


def test_snapshot_no_live_references_and_insufficient_data_is_not_valid():
    p = scenario('F01').project; ctx = context(p)
    p.physical_world.objects.clear()
    assert SpatialQueries(ctx, ProjectSpatialGeometry()).physical_brushes().value
    legacy = replace(ctx, query_data=None)
    c = GeneratedCandidate.from_brush('candidate:test', ctx.sources, create_box_brush(16,16,0,32,32,16))
    assert SpatialQueries(legacy, ProjectSpatialGeometry()).evaluate(c).state is not ConstraintState.SATISFIED


def test_preview_cancel_and_commit_preparation_are_non_destructive():
    p = scenario('F07').project; before = deepcopy(p)
    session, g = proposal(p, source_id='semantic:room-a')
    assert session.preview_frame.wireframes
    commit = PhysicalCommitService().propose_generation(p, g, session._current(p,16,None))
    assert set(commit.preserved_physical_ids) == {o.id for o in p.physical_world.objects}
    assert p == before
    session.cancel(g.id); assert session.preview_frame is None and p == before


@pytest.mark.parametrize('name', ['F08', 'F09'])
def test_provenance_manual_conflict_and_partial_brush_replacement_limit(name):
    s = scenario(name); p = s.project; before = deepcopy(p)
    if name == 'F08':
        with pytest.raises(ValueError, match='MANUAL_CONFLICT'): regeneration_set(p, s.generated_ids)
    else:
        ids, data = regeneration_set(p, s.generated_ids)
        assert ids == s.generated_ids and data['generator_id'] == 'dmd.box_array'
        owner = next(o for o in p.physical_world.objects if o.id in ids)
        with pytest.raises(ValueError, match='SELECT_GENERATED_GROUP'):
            regeneration_set(p, (PhysicalEditingService().brush_ids(owner)[0],))
    assert p == before


def test_candidate_cannot_claim_two_semantic_owners():
    p = scenario('F01').project; session, g = proposal(p)
    c = g.result.candidates[0]
    invalid = replace(c, sources=c.sources+(SourceReference('other:owner',1),))
    g = replace(g, result=replace(g.result, candidates=(invalid,)))
    before = deepcopy(p)
    with pytest.raises(ValueError, match='SINGLE_SEMANTIC_OWNER'):
        PhysicalCommitService().propose_generation(p,g,session._current(p,16,None))
    assert p == before


@pytest.mark.parametrize('change', ['geometry', 'opening', 'semantic', 'relation'])
def test_accept_conflict_preserves_geometry_and_redo(app, change):
    doc = DocumentController(SimpleNamespace(autosave_interval=lambda:3600)); doc.autosave_timer.stop()
    doc.replace_project(scenario('F01').project)
    ctrl = GenerationController(doc, support['registry'](), GridService(16))
    try:
        g = ctrl.generate('dmd.box_array','1.0.0',support['parameters'](),scope='SELECTED',deck_id='deck:d',source_ids=('room:r',),seed=17)
        assert ctrl.preview(g.id)
        doc.undo_stack.push(QUndoCommand('redo sentinel')); doc.undo_stack.undo()
        p = doc.project
        if change == 'geometry': p.physical_world.objects[0].brushes = p.physical_world.objects[0].brushes[1:]
        elif change == 'opening': p.physical_world.openings.append({'id':'opening:new','bounds':[16,16,0,32,32,16]})
        elif change == 'semantic': p.semantic_world.objects[0].height += 16
        else: p.semantic_world.relationships.append({'source_id':'room:r','target_id':'room:r','kind':'CUSTOM'})
        before = deepcopy(p)
        with pytest.raises((ValueError,RuntimeError)): ctrl.accept(g.id)
        assert p == before and doc.undo_stack.canRedo() and doc.undo_stack.index() == 0
    finally: doc.deleteLater(); app.processEvents()


def test_real_transaction_replacement_save_export_and_uv_preservation(app,tmp_path):
    doc = DocumentController(SimpleNamespace(autosave_interval=lambda:3600)); doc.autosave_timer.stop()
    fixture = scenario('F09'); doc.replace_project(fixture.project)
    ctrl = GenerationController(doc, support['registry'](), GridService(16))
    try:
        before = deepcopy(doc.project)
        g = ctrl.regenerate_selected(fixture.generated_ids, {**support['parameters'](), 'rows':1})
        assert ctrl.preview(g.id)
        exporter = Doom3MapExporter()
        baseline = exporter.export_project(doc.project.as_map_project(),tmp_path/'baseline.map',include_player_start=False,include_light=False).read_bytes()
        assert doc.project == before
        # The active preview cannot affect the accepted-only exporter.
        assert baseline == exporter.export_project(before.as_map_project(),tmp_path/'preview.map',include_player_start=False,include_light=False).read_bytes()
        result = ctrl.accept(g.id); after = deepcopy(doc.project)
        assert doc.undo_stack.count() == 1
        assert set(result.replaced_ids) == set(fixture.generated_ids)
        preserved = [o for o in before.physical_world.objects if o.id not in fixture.generated_ids]
        assert all(o in after.physical_world.objects for o in preserved)
        assert after.physical_world.openings == before.physical_world.openings
        doc.undo_stack.undo(); assert doc.project == before
        doc.undo_stack.redo(); assert doc.project == after
        store = DmdProjectStore(); restored = store.open(store.save(after,tmp_path/'accepted.dmd'))
        assert serialize_project(restored) == serialize_project(after)
        regeneration_set(restored,result.physical_ids)
        exported = exporter.export_project(restored.as_map_project(),tmp_path/'accepted.map',include_player_start=False,include_light=False).read_text()
        assert exported.count('brushDef3') == len(restored.physical_world.brushes())
    finally: doc.deleteLater(); app.processEvents()
