from dataclasses import replace
import pytest
from tests.test_room_pair import (editor, pair, serialize_project, deserialize_project,
                                  RoomPairCommand, spec, DMDProject, stage_layout)
from tests.test_post_m19_3_construction import launch
from dmd.project.modular_layout import place_layout


def connect(p,a,b):
    cmd=RoomPairCommand(p,[a.id,b.id],'Connect',16,None)
    cmd.redo()
    return cmd


@pytest.mark.parametrize('target,x,y',[(0,-480,0),(1,960,0),(1,480,480),(2,240,480)])
def test_extend(target,x,y):
    p,ids=pair((480,0,0))
    connect(p,*p.physical_world.objects)
    owner=p.physical_world.objects[target].id
    p=deserialize_project(serialize_project(p))
    p=place_layout(p,replace(spec(),x=x,y=y),16)[0]
    before=serialize_project(p)
    objs=p.physical_world.objects
    source=next(o for o in objs if o.id==owner)
    cmd=connect(p,source,objs[-1])
    after=serialize_project(p)
    assert len(objs)==5 and serialize_project(deserialize_project(after))==after
    with pytest.raises(ValueError):
        connect(p,source,objs[3])
    cmd.undo()
    assert serialize_project(p)==before
    cmd.redo()
    assert serialize_project(p)==after


@pytest.mark.parametrize('target,x,y',[(0,-480,0),(1,224,480)])
def test_native_route(target,x,y):
    p=stage_layout(DMDProject.new('Route'),spec('LINE'),16)[0]
    p=place_layout(p,replace(spec(),x=x,y=y),16)[0]
    objs=p.physical_world.objects
    connect(p,objs[target],objs[-1])
    assert len(p.physical_world.openings)==2


def test_branch_twice():
    p,_=pair((480,0,0))
    connect(p,*p.physical_world.objects)
    corridor=p.physical_world.objects[-1].id
    for y in (480,-480):
        p=place_layout(p,replace(spec(),x=240,y=y),16)[0]
        objs=p.physical_world.objects
        connect(p,next(o for o in objs if o.id==corridor),objs[-1])
    assert len(objs)==7


def test_add_preset_after_connect(editor):
    p,ids=pair((480,0,0))
    connect(p,*p.physical_world.objects)
    editor.document.replace_project(p)
    editor.grid.set_value(16)
    before=serialize_project(p)
    d=launch(editor,'Rooms + straight corridor')
    d.mode.setCurrentIndex(2)
    assert d.mode.currentIndex()==4
    d.fields['x'].setValue(960)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    d.accept_button.click()
    assert len(p.physical_world.objects)==6
    editor.document.undo_stack.undo()
    assert serialize_project(p)==before
