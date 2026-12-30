from copy import deepcopy
from dataclasses import replace
import runpy
import pytest
from PySide6.QtTest import QTest
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.persistence import DmdProjectStore
from dmd.project.physical_commit import PhysicalCommitService, CommitScope
from dmd.project.physical_editing import create_manual_block
from tests.test_post_m19_3_construction import editor, launch
from tests.test_post_m19_3_spatial_context import pick, start
from tests.test_post_m19_3_layout_placement import site


def orbital(w):
    w.workspace.spatial_view.setCurrentText("Orbital")
    v=w.construction.view
    v.frame_project()
    QTest.qWait(140)
    assert v.view_mode.value=="Orbital" and w.workspace.cutaway.isVisible()
    return v


def test_orbit_and_export(editor,tmp_path):
    w=editor
    p=w.document.project
    group=p.physical_world.objects[0]
    exporter=Doom3MapExporter()
    def serialized():
        return [exporter._write_brush(b,i) for i,b in enumerate(group.brushes)]
    before=serialized()
    v=orbital(w)
    near=set(v._ghosts)
    assert len(near)==3
    for yaw in (45,135,225,315,45):
        v._orbit(yaw-v.camera.yaw,0)
        v.camera.pan_x=22
        v.camera.pan_y=-13
        v.repaint()
        QTest.qWait(70)
        assert len(v._ghosts)==3
        assert (near==set(v._ghosts))==(yaw==45)
        point=(120,144,0)
        origin,f=v._camera_ray(v._project(point))
        assert tuple(a-b*origin[2]/f[2] for a,b in zip(origin,f))==pytest.approx(point)
    w.selection.set_selection((group.id,))
    v.frame_space()
    assert v.camera.target==(160,160,96)
    w.workspace.cutaway.setChecked(False)
    QTest.qWait(120)
    assert not v._ghosts
    assert serialized()==before and not w.document.undo_stack.count()
    store=DmdProjectStore()
    path=tmp_path/"orbital.dmd"
    store.save(p,path)
    assert store.open(path).physical_world==p.physical_world


@pytest.mark.parametrize("kind",["ROOM","CORRIDOR"])
def test_concave(editor,kind):
    p=runpy.run_path("tests/test_m17_2_spatial_queries.py")["project"]()
    source=p.semantic_world.objects[0]
    source.kind=kind
    source.footprint=((0,0),(320,0),(320,96),(96,96),(96,320),(0,320))
    service=PhysicalCommitService()
    service.commit(p,service.propose(p,scope=CommitScope.READY_OBJECTS))
    start(editor,project=p)
    v=orbital(editor)
    assert v._ghosts and all(role!="FLOOR" for _,role in v._ghosts.values())
    v._orbit(0,-48)
    QTest.qWait(100)
    assert pick(editor,(32,160,0)).owner_type==kind


def test_connected(editor,site):
    editor.document.replace_project(site)
    v=orbital(editor)
    assert {owner for owner,_ in v._ghosts.values()}=={o.id for o in site.semantic_world.objects}
    assert len(site.physical_world.openings)==2


def test_obstacle_and_decks(editor):
    p=editor.document.project
    block=create_manual_block("obstacle",(96,96,80,208,208,112),"single")
    p.physical_world.objects.append(block)
    start(editor)
    v=orbital(editor)
    v._orbit(0,-49)
    QTest.qWait(110)
    assert not any(k[0]==block.id for k in v._ghosts)
    pick(editor,(160,160,0),False)
    other=deepcopy(p.semantic_world.objects[0])
    other.id="upper"
    other.deck_id="upper"
    p.decks.append(replace(p.decks[0],id="upper"))
    p.semantic_world.objects.append(other)
    p.editor_state["active_deck_id"]="upper"
    assert not set(v._shells()).intersection({p.semantic_world.objects[0].id})


def test_explicit_faces(editor):
    v=orbital(editor)
    v.set_selection_mode("FACE")
    for point,role in [((160,160,208),"CEILING"),((160,0,80),"WALL")]:
        hit=v._exact_hit(v._project(point))
        assert v._ghosts[hit[2],hit[3].brush_id][1].startswith(role)


def test_view_equivalence(editor):
    start(editor)
    point=(160,160,0)
    pick(editor,point)
    def candidates():
        return editor.generation.session.lifecycle.active.result.candidates
    before=candidates()
    orbital(editor)
    pick(editor,point)
    assert candidates()==before


@pytest.mark.parametrize("title",["Beam","Frame","Pillars","Flat wall panel","Flat floor platform","Stairs","Box array","Flat ceiling drop"])
def test_inspector(editor,title):
    w=editor
    p=w.document.project
    before=deepcopy(p.physical_world)
    w.selection.set_selection((p.physical_world.objects[0].id,))
    v=orbital(w)
    d=launch(w,title)
    QTest.qWait(130)
    assert d.isVisible() and v.view_mode.value=="Orbital"
    w.construction.cancel()
    assert before==p.physical_world and not w.document.undo_stack.count()
