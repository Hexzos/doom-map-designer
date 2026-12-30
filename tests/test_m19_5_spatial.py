from copy import deepcopy
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QTest

from dmd.core.geometry import create_box_brush
from dmd.core.generative.contracts import GeneratorDiagnostic, SemanticScope
from dmd.core.generative.spatial import ConstraintState
from dmd.gui.placement_feedback import preview_error
from dmd.gui.selection.service import ComponentRef
from dmd.persistence import serialize_project, deserialize_project
from dmd.project.architectural_surfaces import resolve_surface
from dmd.project.generative_context import capture_context
from dmd.project.placement_context import eligible_surface, PlacementError
from dmd.project.wall_shaping import check_wall_patch, selected_wall
from tests.test_post_m19_3_construction import editor, launch
from tests.test_post_m19_3_layout_placement import site


def snapshot(p, i=3):
    g = p.physical_world.objects[0]
    owner = p.semantic_world.get(g.semantic_object_id)
    return capture_context(p, scope=SemanticScope.SELECTED, deck_id=owner.deck_id,
                           grid_step=16, source_ids=(owner.id,),
                           structural_selection=(g.id, g.properties['brush_ids'][i]))


def test_connected_support(site):
    before = deepcopy(site)
    ctx = snapshot(site)
    box = create_box_brush(128,16,128,144,96,144)
    for i in (3,5):
        with pytest.raises(ValueError, match='OUTSIDE_SUPPORTED'):
            check_wall_patch(selected_wall(snapshot(site,i)), box)
    surface = resolve_surface(ctx)
    assert (surface.axis,surface.sign,surface.coordinate) == (0,-1,144)
    assert len(surface.pieces) == 3 and len(surface.openings) == 1
    surface.check_contact(box)
    assert surface.queries.unoccupied(surface.pieces[0]).state is ConstraintState.VIOLATED
    assert site == before
    site.physical_world.objects.clear()
    surface.check_contact(box)
    with pytest.raises(ValueError, match="SUPPORT_INSUFFICIENT"):
        surface.check_contact(create_box_brush(128,16,112,144,96,144))
    with pytest.raises(ValueError):
        surface.check_contact(create_box_brush(160,16,128,176,96,144))


@pytest.mark.parametrize('gap',[0,1])
def test_split_floor(site,gap):
    g = site.physical_world.objects[0]
    g.brushes = (create_box_brush(0,0,-16,80,160,0), *g.brushes[1:],
                 create_box_brush(80+gap,0,-16,160,160,0))
    g.properties['brush_roles'].append('FLOOR')
    g.properties['brush_ids'].append('split')
    surface = resolve_surface(snapshot(site,0))
    box = create_box_brush(64,64,0,96,96,16)
    if gap:
        with pytest.raises(ValueError,match='SUPPORT_INSUFFICIENT'):
            surface.check_contact(box)
    else:
        surface.check_contact(box)


def test_seam_or_corner(site):
    g = site.physical_world.objects[0]
    def hit(i, normal):
        j = next(j for j,p in enumerate(g.brushes[i].planes) if (p.a,p.b,p.c)==normal)
        ref = ComponentRef(g.id,g.properties['brush_ids'][i],"FACE","test",j)
        return 1., (1.,None,g.id,ref,())
    a,b = (hit(i,(-1,0,0)) for i in (3,5))
    for hits in ([a,b],[b,a]):
        assert eligible_surface(site,hits,'WALL',None,True)[1] == 3
        assert eligible_surface(site,hits,'WALL',None,True,(g.id,b[1][3].brush_id))[1] == 5
    with pytest.raises(PlacementError):
        eligible_surface(site,[a,hit(5,(0,0,-1))],'WALL',None,True)


def test_feedback(editor,monkeypatch):
    logs = []
    monkeypatch.setattr(editor.output_panel,'write',logs.append)
    a = SimpleNamespace(diagnostics=[GeneratorDiagnostic("OPENINGS_BLOCKED","test raw",source_ids=("internal",))],
                        state=SimpleNamespace(value="INVALID"))
    for _ in range(4):
        assert 'block an opening' in str(preview_error(editor,a))
    assert len(logs)==1 and 'internal' in logs[0] and 'test raw' in logs[0]


@pytest.mark.parametrize('action',['save','export_map_dialog'])
def test_file_failure(editor,action,monkeypatch):
    from dmd.gui.main_window import QFileDialog,Doom3MapExporter
    def fail(*args):
        raise PermissionError("test permission")
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args: ('never-written',''))
    monkeypatch.setattr(editor.document,'save',fail)
    monkeypatch.setattr(Doom3MapExporter,'export_project',fail)
    getattr(editor,action)()
    assert 'folder access' in editor.statusBar().currentMessage()


def test_composite_ui(editor,site,tmp_path):
    w = editor
    w.document.replace_project(site)
    w.grid.set_value(16)
    g = site.physical_world.objects[0]
    w.selection.set_selection((g.properties['brush_ids'][3],))
    d = launch(w,'Wall element')
    stack = w.document.undo_stack
    before = deepcopy(site.physical_world)
    for k,v in dict(along=16,elevation=128,length=80,section=16,projection=16).items():
        d.wall_fields[k].setValue(v)
    w.construction.stop()
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    QTest.qWait(100)
    assert w.grab().save(str(tmp_path/'wall.png'))
    d.wall_fields['elevation'].setValue(112)
    d.preview()
    assert not d.accept_button.isEnabled() and 'continuous' in d.status.text()
    assert w.generation.session.lifecycle.active is None
    assert w.construction.view._generation_preview is None
    QTest.qWait(120)
    assert w.construction.view._generation_preview is None
    assert w.grab().save(str(tmp_path/'gap.png'))
    assert stack.count()==0 and site.physical_world==before
    d.wall_fields['elevation'].setValue(128)
    d.preview()
    d.accept_button.click()
    after = deepcopy(w.document.project.physical_world)
    assert stack.count()==1 and len(after.objects)==len(before.objects)+1
    assert after.openings==before.openings
    payload = serialize_project(w.document.project)
    path = tmp_path/'accepted.dmd'
    path.write_text(payload,encoding='utf8')
    restored = deserialize_project(path.read_text('utf8'))
    assert serialize_project(restored) == payload
    # The DMD serializer orders objects by ID, while Undo must restore insertion order.
    assert sorted(restored.physical_world.objects,key=lambda o:o.id)==sorted(after.objects,key=lambda o:o.id)
    assert restored.physical_world.openings==after.openings
    stack.undo()
    assert 'Applied' not in w.statusBar().currentMessage()
    assert w.document.project.physical_world==before
    stack.redo()
    assert w.document.project.physical_world==after


def test_reference_has_no_implicit_owner(site):
    from dmd.project.physical_editing import create_manual_block
    g = create_manual_block('Reference', (0,0,0,16,16,16))
    g.properties.update(provenance='MAP_REFERENCE',brush_roles=['FLOOR'])
    site.physical_world.objects.append(g)
    ref = ComponentRef(g.id,g.properties['brush_ids'][0],'FACE','reference',1)
    with pytest.raises(PlacementError):
        eligible_surface(site, [(1., (1.,None,g.id,ref,()))], 'FLOOR', None, True)
    assert not g.semantic_object_id
