import pytest
from PySide6.QtTest import QTest
from tests.test_room_pair import pair,editor,RoomPairCommand,serialize_project,deserialize_project
from dmd.gui.commands.brush_commands import DeletePhysicalGroupsCommand
from dmd.project.authoring import ensure_authoring_editable
from dmd.project.physical_commit import PhysicalCommitService,CommitScope


@pytest.mark.parametrize("step",[8,16])
@pytest.mark.parametrize("offset",[(448,0,0),(-480,0,0),(0,512,0),(0,-480,0)])
def test_structure(step,offset):
    p,ids=pair(offset)
    before=serialize_project(p)
    c=RoomPairCommand(p,ids,'Connect',step,None)
    assert all(s.material=='textures/common/caulk' for b in c.proposed for s in b.surfaces)
    assert len(c.frame().wireframes)==10 and len(c.mapping)==2
    assert serialize_project(p)==before
    c.redo()
    restored=deserialize_project(serialize_project(p))
    for o in c.before:
        g=next(g for g in restored.physical_world.objects if g.id==o.id)
        assert g.semantic_object_id==o.semantic_object_id
        for k,b in zip(o.properties['brush_ids'],o.brushes):
            if k not in c.mapping:
                assert g.brushes[g.properties['brush_ids'].index(k)]==b
    from dmd.gui.commands.brush_commands import GroupPhysicalObjectsCommand,UngroupPhysicalBrushesCommand,TransformPhysicalGroupsCommand
    for command in (DeletePhysicalGroupsCommand,GroupPhysicalObjectsCommand,UngroupPhysicalBrushesCommand):
        with pytest.raises(ValueError,match="Undo the room edit"):command(restored,ids)
    with pytest.raises(ValueError):TransformPhysicalGroupsCommand(restored,ids,"MOVE",(16,0,0))
    with pytest.raises(ValueError):ensure_authoring_editable(restored,restored.semantic_world.objects[0])
    service=PhysicalCommitService()
    saved=serialize_project(restored)
    with pytest.raises(ValueError):
        service.commit(restored,service.propose(restored,scope=CommitScope.READY_OBJECTS))
    assert serialize_project(restored)==saved


@pytest.mark.parametrize("change",["locked","ambiguous","occupied","thin","level","gap"])
def test_invalid(change):
    p,ids=pair((480,288 if change=="thin" else 0,16 if change=="level" else 0))
    if change=="locked":p.physical_world.objects[0].properties['physical_locked']=True
    if change=="ambiguous":ids=ids[:1]
    if change=="occupied":p.physical_world.openings.append(dict(bounds=[352,128,0,416,192,112]))
    if change=="gap":p,ids=pair((320,0,0))
    with pytest.raises(ValueError):RoomPairCommand(p,ids,'Connect',16,None)


@pytest.mark.parametrize('op',['Joint','Connect'])
def test_interaction(editor,tmp_path,op):
    w=editor
    p,ids=pair((480,0,0))
    w.document.replace_project(p)
    w.grid.set_value(16)
    w.selection.set_selection(tuple(ids))
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText('Perspective')
    v.frame_project()
    before=serialize_project(p)
    w.room_pair(op)
    d=w.construction.active
    QTest.qWait(180)
    assert w.grab().save(str(tmp_path/'perspective.png'))
    assert v._generation_preview and serialize_project(p)==before
    w.workspace.spatial_view.setCurrentText('Orbital')
    v.frame_project()
    v._orbit(20,0)
    if op=='Connect':d.offset.setValue(1)
    QTest.qWait(150)
    assert w.grab().save(str(tmp_path/'orbital.png'))
    assert v._generation_preview
    w.grid.set_value(8)
    assert not v._generation_preview and not d.accept_button.isEnabled()
    d.preview()
    w.selection.clear()
    assert not d.accept_button.isEnabled()
    w.selection.set_selection(tuple(ids))
    d.preview()
    p.physical_world.objects[1].name='changed'
    d.commit()
    assert not w.document.undo_stack.count()
    w.construction.cancel()
    w.construction.cancel()
    assert not v._generation_preview
    w.room_pair(op)
    w.construction.active.accept_button.click()
    assert w.document.undo_stack.count()==1
    w.document.undo_stack.undo()
    assert p.physical_world.objects[1].name=='changed'


def test_painted_rooms_and_existing_semantics():
    from copy import deepcopy
    from dmd.core.geometry import SurfaceState
    from dmd.project.modular_layout import place_layout
    from tests.test_post_m19_3_construction import spec,stage_layout,DMDProject
    from dataclasses import replace
    p=stage_layout(DMDProject.new('Paint'),spec(),16)[0]
    p=place_layout(p,replace(spec(),x=480),16)[0]
    a,b=p.physical_world.objects
    face=SurfaceState(material='textures/test/panel',shift_u=12,rotation=45)
    for br in a.brushes:
        br.surfaces[:]=[face]*len(br.planes)
    original=deepcopy(p.semantic_world)
    c=RoomPairCommand(p,(a.id,b.id),'Connect',16,None)
    c.redo()
    assert p.semantic_world==original and not p.physical_world.openings
    first=p.physical_world.objects[0]
    ids=first.properties['room_pair_edit']['pieces']
    for key in ids:
        piece=first.brushes[first.properties['brush_ids'].index(key)]
        assert face in piece.surfaces
        assert all(s==face or s.material=='textures/common/caulk' for s in piece.surfaces)
    assert p.physical_world.objects[-1].semantic_object_id is None
