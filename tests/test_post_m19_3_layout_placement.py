"""Independent layout insertion, existing evidence is never a test output."""
from copy import deepcopy
from dataclasses import replace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from dmd.core.connector_placement import ConnectorReservation, PlannedConnectorType
from dmd.core.deck_import import LayoutBounds2D
from dmd.core.deck_region import DeckRegion
from dmd.project.modular_layout import (Layout,LAYOUT_ROUTES,place_layout,stage_layout,
                                          regenerate_layout,_identities)
from dmd.project.physical_editing import create_manual_block
from dmd.project.model import DMDProject
from dmd.persistence import serialize_project,deserialize_project
from tests.test_post_m19_3_construction import editor,launch
from tests.test_post_m19_3_spatial_context import orient


def layout(**changes):
    return replace(Layout("default","LINE",0,0,0,160,96,160,16,128),**changes)


@pytest.fixture
def site():
    return stage_layout(DMDProject.new("Site"),layout(),16)[0]


@pytest.mark.parametrize("route",LAYOUT_ROUTES)
def test_independent_routes(site,route):
    site.materials["references"]["textures/test"]={"name":"Test"}
    saved=deepcopy(site)
    s=layout(route=route,x=1024,y=512,z=64)
    p,proposal,result,frame=place_layout(site,s,16)
    assert site==saved
    assert p.decks==site.decks and p.materials==site.materials
    assert p.semantic_world.objects[:3]==site.semantic_world.objects
    assert p.physical_world.objects[:3]==site.physical_world.objects
    assert p.physical_world.openings[:2]==site.physical_world.openings
    assert p.semantic_world.relationships[:2]==site.semantic_world.relationships
    assert len(result.preserved_ids)==3 and not result.replaced_ids
    assert len(frame.wireframes)==proposal.proposed_brush_count==result.brush_count
    new={o.id for o in p.semantic_world.objects[3:]}
    assert len(new)==1+2*len(LAYOUT_ROUTES[route])
    assert len(p.physical_world.openings)==len(p.semantic_world.relationships)==len(new)+1
    for item in p.semantic_world.relationships[2:]:
        assert {item["source_id"],item["target_id"]}<=new
    for item in p.physical_world.openings[2:]:
        assert {item["source_semantic_id"],item["target_semantic_id"]}<=new
    for item in p.physical_world.objects[3:]:
        assert item.semantic_object_id in new
        assert item.id in p.semantic_world.get(item.semantic_object_id).generated_object_ids
    assert all(o.base_z==64 and o.properties["layout"]["x"]==1024 for o in p.semantic_world.objects[3:])
    assert serialize_project(deserialize_project(serialize_project(p)))==serialize_project(p)


@pytest.mark.parametrize("angle,delta",[(0,(288,0)),(90,(0,288)),(180,(-288,0)),(270,(0,-288))])
def test_rotation_matches_physical_opening_and_owner(site,angle,delta):
    p,_,_,frame=place_layout(site,layout(x=1280,y=512,z=96,rotation=angle),16)
    a,_,b=p.semantic_world.objects[-3:]
    assert a.footprint[0]==(1280,512)
    assert b.footprint[0]==(1280+delta[0],512+delta[1])
    cuts=p.physical_world.openings[-2:]
    assert all(o["contact_axis"]==("y" if angle%180 else "x") for o in cuts)
    assert min(v[2] for wire in frame.wireframes for v in wire.vertices)==80
    assert all(o["bounds"][2]==96 for o in cuts)
    assert set(a.footprint)=={v[:2] for v in frame.wireframes[0].vertices}


def test_unique_repeat_and_regeneration_protection(site):
    first=layout(x=768,y=128)
    p=place_layout(site,first,16)[0]
    q=place_layout(p,replace(first,x=1536),16)[0]
    ids=list(_identities(q))
    assert len(ids)==len(set(ids))
    with pytest.raises(ValueError,match="already exists"):place_layout(q,first,16)
    with pytest.raises(ValueError,match="differs"):regenerate_layout(q,first,16)
    assert len(regenerate_layout(site,layout(route="U",rotation=270),16)[0].physical_world.openings)==6


def test_other_deck_and_contact(site):
    site.add_deck(DeckRegion("upper","Upper",384))
    p=place_layout(site,layout(deck="upper",z=384),16)[0]
    assert all(o.deck_id=="upper" for o in p.semantic_world.objects[-3:])
    with pytest.raises(ValueError):place_layout(site,layout(deck="upper"),16)
    with pytest.raises(ValueError):place_layout(site,layout(deck="missing",x=640),16)
    q=place_layout(site,layout(route="ROOM",x=448),16)[0]
    assert q.physical_world.openings==site.physical_world.openings
    assert q.semantic_world.relationships==site.semantic_world.relationships
    assert len(q.physical_world.objects[-1].brushes)==6


@pytest.mark.parametrize("block",["solid","Opening","reservation","grid","angle","semantic"])
def test_blocks_site_without_side_effects(site,block):
    s=layout(route="ROOM",x=768)
    reservations=()
    if block=="solid":
        site.physical_world.objects.append(create_manual_block("Box",(800,32,16,816,48,32),"existing"))
    if block=="Opening":
        site.physical_world.openings.append(dict(id="cut",bounds=[800,32,0,832,64,128]))
    if block=="reservation":
        reservations=(ConnectorReservation("shaft",PlannedConnectorType.LIFT_SHAFT,
            LayoutBounds2D(800,832,32,64),0,128,"a","b","COMMITTED"),)
    if block=="grid":s=replace(s,x=769)
    if block=="angle":s=replace(s,rotation=45)
    if block=="semantic":
        site.physical_world.objects.clear()
        s=replace(s,x=0)
    before=deepcopy(site)
    with pytest.raises(ValueError,match={"Opening":"Opening","reservation":"reservation"}.get(block)):
        place_layout(site,s,16,reservations)
    assert site==before


def test_gap_in_l_and_far_reservation(site):
    site.physical_world.objects.append(create_manual_block("Gap",(800,320,0,832,352,128),"gap"))
    res=(ConnectorReservation("shaft",PlannedConnectorType.LIFT_SHAFT,
         LayoutBounds2D(832,848,320,352),0,128,"a","b","COMMITTED"),)
    assert place_layout(site,layout(route="L",x=768),16,res)[3].wireframes


def test_ui_place_repeat_cancel_and_undo(editor,tmp_path):
    w=editor
    p=w.document.project
    orient(w,"Top")
    view=w.construction.view
    view.camera.distance=1100
    view.camera.target=(400,-160,0)
    QTest.qWait(100)
    original=serialize_project(p)
    d=launch(w,"Rooms + straight corridor")
    assert d.mode.currentText()=="Place Layout"
    assert not d.accept_button.isEnabled()
    def click(x):
        pt=view._project((x,64,0)).toPoint()
        assert view.rect().contains(pt)
        QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=pt)
    click(384)
    assert d.accept_button.isEnabled(),d.status.text()
    assert d.fields["x"].value()==384
    assert len(view._generation_preview.wireframes)==20
    assert serialize_project(p)==original
    d.fields["rotation"].setCurrentIndex(1)
    assert not d.accept_button.isEnabled() and not view._generation_preview
    # The 90 degree turn at X 384 now extends left into the original room.
    d.preview()
    assert not d.accept_button.isEnabled() and not view._generation_preview
    d.fields["x"].setValue(544)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    w.construction.cancel()
    assert serialize_project(p)==original and not view._generation_preview
    d=launch(w,"Rooms + straight corridor")
    click(384)
    QTest.qWait(220)
    assert d.accept_button.isEnabled(),d.status.text()
    assert view._generation_preview and len(view._generation_preview.wireframes)==20
    assert w.grab().save(str(tmp_path/"place.png"))
    w.construction.repeat.setChecked(True)
    d.accept_button.click()
    stack=w.document.undo_stack
    assert stack.count()==1 and w.construction.active is d,d.status.text()
    once=serialize_project(p)
    click(384)
    assert not d.accept_button.isEnabled() and not view._generation_preview
    d.fields["x"].setValue(1024)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    d.accept_button.click()
    assert stack.count()==2 and len(p.semantic_world.objects)==7
    w.construction.cancel()
    twice=serialize_project(p)
    stack.undo()
    assert serialize_project(p)==once
    stack.undo()
    assert serialize_project(p)==original
    stack.redo()
    stack.redo()
    assert serialize_project(p)==twice


def test_stale_layout_keeps_redo(editor):
    w=editor
    d=launch(w,"Standard room")
    d.fields["x"].setValue(512)
    d.preview()
    d.accept_button.click()
    stack=w.document.undo_stack
    stack.undo()
    d=launch(w,"Standard room")
    d.fields["x"].setValue(768)
    d.preview()
    assert d.accept_button.isEnabled()
    p=w.document.project
    p.semantic_world.objects[0].name="Changed"
    before=serialize_project(p)
    d.commit()
    assert stack.canRedo() and serialize_project(p)==before and not d.accept_button.isEnabled()
    assert not w.construction.view._generation_preview


def test_deck_grid_and_reservation_change(editor):
    w=editor
    p=w.document.project
    p.add_deck(DeckRegion("other","Other",512))
    p.editor_state["active_deck_id"]="other"
    d=launch(w,"Standard room")
    assert d.fields["deck"].currentData()=="other"
    d.fields["z"].setValue(512)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    d.fields["deck"].setCurrentIndex(0)
    assert not d.accept_button.isEnabled()
    d.preview()
    w.grid.set_value(32)
    assert not d.accept_button.isEnabled()
    w.grid.set_value(16)
    d.preview()
    assert d.accept_button.isEnabled()
    d.controller.reservations=lambda:()
    d.commit()
    assert not d.accept_button.isEnabled() and not w.document.undo_stack.count()


@pytest.mark.parametrize("mode",["Perspective","Free"])
def test_click_on_free_plane(editor,mode):
    w=editor
    d=launch(w,"Standard room")
    orient(w,mode)
    view=w.construction.view
    view.camera.position=tuple(x-520*v for x,v in zip((640,128,0),view.camera.look_forward))
    QTest.qWait(90)
    QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=view._project((640,128,0)).toPoint())
    assert d.accept_button.isEnabled(),d.status.text()
    assert (d.fields["x"].value(),d.fields["y"].value())==(640,128)
    # The world-space proposal survives camera changes. Front is review-only.
    frame=view._generation_preview
    w.workspace.spatial_view.setCurrentText("Front")
    assert d.accept_button.isEnabled() and view._generation_preview is frame
    w.grid.set_value(8 if w.grid.value!=8 else 16)
    assert not d.accept_button.isEnabled() and not view._generation_preview


def test_new_layout_ui(editor):
    w=editor
    p=DMDProject.new("Empty")
    w.document.replace_project(p)
    w.grid.set_value(16)
    d=launch(w,"L route")
    assert d.mode.currentText()=="New Layout"
    assert d.accept_button.isEnabled(),d.status.text()
    assert not p.decks and not p.semantic_world.objects
    d.accept_button.click()
    assert len(p.decks)==1 and len(p.physical_world.openings)==4
    w.document.undo_stack.undo()
    assert not p.decks and not p.physical_world.objects


def test_real_reservation_and_atomic_failure(editor,monkeypatch):
    w=editor
    d=launch(w,"Standard room")
    reservation=ConnectorReservation("shaft",PlannedConnectorType.LIFT_SHAFT,
        LayoutBounds2D(832,848,320,352),0,128,"a","b","COMMITTED")
    d.controller.reservations=lambda:(reservation,)
    d.fields["x"].setValue(512)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    before=serialize_project(w.document.project)
    from dmd.gui.commands.physical_commands import GeneratePhysicalGeometryCommand
    def fail(*_):
        raise RuntimeError("Simulated failure after preparation")
    monkeypatch.setattr(GeneratePhysicalGeometryCommand,"from_prepared",fail)
    d.commit()
    assert "Simulated failure" in d.status.text()
    assert not w.document.undo_stack.count() and not d.accept_button.isEnabled()
    assert serialize_project(w.document.project)==before
    assert not w.construction.view._generation_preview
