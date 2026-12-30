"""Native viewport regressions. All output is isolated by pytest."""
import runpy
from copy import deepcopy
from dataclasses import asdict

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from dmd.persistence import serialize_project, deserialize_project
from dmd.project.physical_editing import create_manual_block
from dmd.project.placement_context import WorkingPlane, PlacementError, Resolution
from dmd.project.physical_commit import PhysicalCommitService,CommitScope
from dmd.project.modular_layout import stage_layout
from dmd.project.model import DMDProject
from tests.test_post_m19_3_construction import editor, launch, spec

LEFT=Qt.MouseButton.LeftButton


def start(w, title="Pillar", project=None):
    if project is not None:w.document.replace_project(project)
    w.grid.set_value(16)
    group=w.document.project.physical_world.objects[0]
    w.selection.set_selection((group.id,))
    d=launch(w,title)
    orient(w,"Top")
    return d


def orient(w,mode):
    w.workspace.spatial_view.setCurrentText(mode)
    view=w.construction.view
    assert view.view_mode.value==mode
    if mode=="Top":
        view.camera.target=(160,-160,0)
        view.camera.distance=560
        view.camera.pan_x=13
        view.camera.pan_y=-9
    else:
        view.camera.pitch=-70
        view.camera.yaw=25
        view.camera.position=tuple(x-520*v for x,v in zip((160,160,0),view.camera.look_forward))
    QTest.qWait(120)
    assert view.isValid()


def pick(w,xyz,valid=True):
    view=w.construction.view
    pt=view._project(xyz).toPoint()
    assert view.rect().contains(pt)
    QTest.mouseClick(view,LEFT,pos=pt)
    d=w.construction.active
    assert d.accept_button.isEnabled()==valid,d.status.text()
    assert bool(w.generation.session.preview_frame)==valid
    assert not w.construction.timer.isActive()
    return w.construction.placement_context


def test_external_top_free_same_candidates_and_history(editor,tmp_path):
    w=editor
    d=start(w)
    p=w.document.project
    before=deepcopy(p.physical_world)
    relations=deepcopy(p.semantic_world.relationships)
    samples=[]
    for mode in ("Perspective","Free","Top"):
        orient(w,mode)
        if mode=="Perspective":
            assert max(vertex[2] for hit in w.construction.view._geometry_hits for vertex in hit[4])==208
        pos=pick(w,(160,160,0))
        assert pos.world==(160,160,0) and pos.normal==(0,0,1)
        assert pos.clear_height==192 and pos.context.relevant_revision
        result=w.generation.session.lifecycle.active.result
        assert result.valid
        samples.append((pos.context.relevant_revision,[asdict(c.to_brush()) for c in result.candidates]))
        assert before==p.physical_world and relations==p.semantic_world.relationships
        assert not w.document.undo_stack.count()
        assert w.grab().save(str(tmp_path/f"{mode}.png"))
    assert samples[0]==samples[1]==samples[2]
    old=d.proposal_id
    assert pick(w,(192,160,0)).world==(192,160,0)
    assert old!=d.proposal_id
    pick(w,(352,160,0),False)
    assert not w.construction.placement_context
    QTest.qWait(270)
    assert not d.accept_button.isEnabled()
    pick(w,(160,160,0))
    w.construction.repeat.setChecked(True)
    d.accept_button.click()
    assert w.document.undo_stack.count()==1 and w.construction.active is d
    assert not d.accept_button.isEnabled()
    pick(w,(208,160,0))
    w.construction.cancel()
    assert not w.generation.session.preview_frame
    after=deepcopy(p.physical_world)
    saved=serialize_project(p)
    assert serialize_project(deserialize_project(saved))==saved
    w.document.undo_stack.undo()
    assert p.physical_world==before
    w.document.undo_stack.redo()
    assert p.physical_world==after


@pytest.mark.parametrize("role",["FLOOR","CEILING"])
def test_local_heights(editor,role):
    e=runpy.run_path("tests/test_m18_4_structural_elements.py")
    a=runpy.run_path("tests/test_m18_2_floor_ceiling.py")
    p=e["support"]["scenario"]("F01").project
    w=editor
    w.document.replace_project(p)
    w.grid.set_value(16)
    launch(w,"Flat floor platform")
    w.construction.cancel()
    ctrl=w.generation
    g=ctrl.generate("dmd.floor_ceiling","1.0.0",{},structural_selection=a["target"](p,role),**e["request"](p))
    assert ctrl.preview(g.id)
    ctrl.accept(g.id)
    d=start(w)
    pos=pick(w,(64,64,0))
    assert pos.clear_height==112 and pos.world[2]==(16 if role=="FLOOR" else 0)
    assert pick(w,(160,160,0)).clear_height==128
    d.fields["height"].setValue(128)
    pick(w,(64,64,0),False)
    assert d.fields["height"].value()==128
    if role=="CEILING":
        d=launch(w,"Fixture housing")
        assert pick(w,(32,48,112)).world[2]==112
        assert d.fields["z"].value()==96


@pytest.mark.parametrize("kind",["ROOM","CORRIDOR"])
def test_concave_owner(editor,kind):
    sp=runpy.run_path("tests/test_m17_2_spatial_queries.py")
    p=sp["project"]()
    source=p.semantic_world.objects[0]
    source.kind=kind
    source.footprint=((0,0),(320,0),(320,96),(96,96),(96,320),(0,320))
    service=PhysicalCommitService()
    service.commit(p,service.propose(p,scope=CommitScope.READY_OBJECTS))
    start(editor,project=p)
    assert pick(editor,(32,160,0)).owner_type==kind
    pick(editor,(160,160,0),False)


@pytest.mark.parametrize("block",["manual","hidden","deck"])
def test_no_pick_through_blocker(editor,block):
    w=editor
    p=w.document.project
    obj=create_manual_block("Object",(96,96,80,160,160,112),"single")
    if block=="deck":
        other=deepcopy(p.semantic_world.objects[0])
        other.id="other"
        other.deck_id="upper"
        from dataclasses import replace
        deck=replace(p.decks[0],id="upper")
        p.decks.append(deck)
        p.semantic_world.objects.append(other)
        obj.properties.update(provenance="GENERATED_PHYSICAL",deck_id="upper",brush_roles=["CEILING"],
                              brush_ids=["other-ceiling"],physical_group_state="GENERATED")
        obj.semantic_object_id=other.id
    if block=="hidden":obj.properties["physical_hidden"]=True
    p.physical_world.objects.append(obj)
    d=start(w)
    pick(w,(128,128,0),False)
    if block=="deck":assert "Deck" in d.status.text()
    else:assert not obj.semantic_object_id


def test_connected_ceiling_and_switch(editor):
    w=editor
    p=stage_layout(DMDProject.new("Line"),spec("LINE"),16)[0]
    openings=deepcopy(p.physical_world.openings)
    group=next(g for g in p.physical_world.objects if g.semantic_object_id==p.semantic_world.objects[0].id)
    d=start(w,project=p)
    w.selection.set_selection((group.id,))
    pick(w,(160,160,0))
    previous=d.proposal_id
    ceiling=launch(w,"Flat ceiling drop")
    assert w.generation.session.lifecycle.active is None or w.generation.session.lifecycle.active.id!=previous
    placement=pick(w,(128,128,192))
    assert placement.role=="CEILING" and placement.normal==(0,0,-1)
    assert ceiling.fields["offset_x"].value()==128
    w.grid.set_value(32)
    assert not ceiling.accept_button.isEnabled()
    assert openings==p.physical_world.openings


def test_polyline_room(editor,tmp_path):
    w=editor
    w.workspace_actions["BRUSH"].trigger()
    v=w.workspace.views["BRUSH"]
    tools=w.tools_panel
    w.workspace.brush_view.setCurrentText("Free")
    w.construction.launch(next(w.construction.list.item(i).data(Qt.ItemDataRole.UserRole)
        for i in range(w.construction.list.count()) if w.construction.list.item(i).text()=="Polyline & extrude"))
    assert w.workspace.brush_view.currentText()=="Top" and v._authored_path is not None
    p=w.document.project
    count=len(p.physical_world.objects)
    origin=v.viewport().rect().center()
    for dx,dy in ((0,0),(140,0),(140,140),(0,140)):
        from PySide6.QtCore import QPoint
        QTest.mouseClick(v.viewport(),LEFT,pos=origin+QPoint(dx,dy))
    assert tools.close_path.isVisible()
    tools.close_path.click()
    tools.path_mode.setCurrentIndex(1)
    base,height,t=tools.path_numbers
    base.setValue(32)
    height.setValue(32)
    t.setValue(16)
    assert not tools.generate_authored_brush.isEnabled()
    height.setValue(128)
    assert tools.generate_authored_brush.isEnabled(),tools.path_help.text()
    QTest.mouseClick(v.viewport(),LEFT,pos=origin)
    assert not w.document.undo_stack.count() and len(p.physical_world.objects)==count
    QTest.qWait(120)
    assert w.grab().save(str(tmp_path/"polyline.png"))
    tools.generate_authored_brush.click()
    obj=p.physical_world.objects[-1]
    assert len(obj.brushes)==6 and not obj.semantic_object_id
    assert w.document.undo_stack.count()==1 and not tools.path_panel.isVisible()
    w.document.undo_stack.undo()
    assert len(p.physical_world.objects)==count
    w.document.undo_stack.redo()
    assert p.physical_world.objects[-1].id==obj.id
    assert v.begin_authored_path()
    v.set_view_mode("Front")
    assert v._authored_path is None


def test_plane_rejections():
    with pytest.raises(PlacementError):WorkingPlane(1,0).intersect(((0,0,0),(0,0,1)),round)
    with pytest.raises(PlacementError):WorkingPlane(2,0).intersect(((0,0,1),(0,0,1)),round)


def test_top_platform_and_obsolete_role(editor):
    w=editor
    d=start(w,"Platform")
    pick(w,(32,32,0))
    d.accept_button.click()
    assert w.document.undo_stack.count()==1
    d=start(w)
    pos=pick(w,(80,64,64))
    assert pos.role=="PLATFORM" and pos.world[2]==64
    group=next(g for g in w.document.project.physical_world.objects if g.id==pos.key[0])
    group.properties["brush_roles"][0]="UNKNOWN"
    with pytest.raises(ValueError):w.generation.accept(d.proposal_id)
    assert w.document.undo_stack.count()==1


def test_ambiguous_slab_and_reselect(editor):
    from dmd.core.geometry import create_box_brush
    w=editor
    p=w.document.project
    group=p.physical_world.objects[0]
    group.brushes=(*group.brushes,create_box_brush(80,80,32,224,224,48))
    group.properties["brush_roles"].append("FLOOR")
    group.properties["brush_ids"].append("upper-floor")
    d=start(w)
    pick(w,(128,128,0),False)
    assert w.construction.resolution==Resolution.AMBIGUOUS
    w.selection.set_selection(("upper-floor",))
    assert pick(w,(128,128,0)).world[2]==48
    w.workspace.spatial_view.setCurrentText("Front")
    assert not d.accept_button.isEnabled()


def test_top_underside_and_wall(editor):
    w=editor
    d=start(w,"Rectangular duct")
    assert pick(w,(128,128,0)).normal==(0,0,-1)
    assert d.fields["z"].value()==176
    d=launch(w,"Wall element")
    w.workspace.spatial_view.setCurrentText("Free")
    view=w.construction.view
    view.camera.position=(160,160,96)
    view.camera.pitch=view.camera.yaw=0
    QTest.qWait(130)
    pos=pick(w,(160,304,96))
    assert pos.plane.name=="XZ" and pos.normal==(0,-1,0)


def test_polyline_cancel_and_open_to_solid(editor):
    w=editor
    w.workspace_actions["BRUSH"].trigger()
    w.workspace.brush_view.setCurrentText("Top")
    v=w.workspace.views["BRUSH"]
    t=w.tools_panel
    for cancel in (True,False):
        assert v.begin_authored_path()
        v._authored_path["points"]=[(0,0,0),(128,0,0),(128,128,0)]
        assert v.finish_authored_path() and t.close_path.isVisible()
        t.close_path.click()
        assert t.generate_authored_brush.isVisible() and t.generate_authored_brush.isEnabled()
        QTest.keyClick(v,Qt.Key.Key_Escape if cancel else Qt.Key.Key_Return)
        assert not t.path_panel.isVisible()
        assert w.document.undo_stack.count()==int(not cancel)

