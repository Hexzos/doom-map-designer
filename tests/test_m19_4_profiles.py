import pytest
from PySide6.QtTest import QTest
from dmd.project.profiles import (Profile, OPTIONS, profile, footprint, extrude,
                                  reconstruct, propose, solid, grid_check)
from dmd.project.xyz import extract, revision, validate_edit, geo
from dmd.project.physical_editing import create_manual_block
from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.model import DMDProject
from dmd.persistence import DmdProjectStore
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from tests.test_post_m19_3_construction import editor
from dmd.gui.construction import Entry


def triangle():
    return Profile.custom(footprint([(0,0),(128,0),(0,128)]))


def scene():
    p=DMDProject.new("Vertex")
    obj=create_manual_block("Prism",(0,0,0,128,128,64),"prism")
    obj.brushes=(extrude(triangle(),"Z",64,(0,0,0),16)[0].to_brush(),)
    p.physical_world.objects.append(obj)
    return p


@pytest.mark.parametrize("kind",OPTIONS)
@pytest.mark.parametrize("axis","XYZ")
def test_sections(kind,axis):
    p=DMDProject.new("Section")
    section=triangle() if kind=="Custom" else profile(kind)
    def build():
        return propose(p,section,axis,64,(0,0,0),16)
    a=build()
    assert a==build() and not p.physical_world.objects
    dim="XYZ".index(axis)
    assert a.bounds[dim+3]-a.bounds[dim]==64
    assert len(a.pieces)==(2 if kind=="Stepped" else 1)
    assert grid_check(a.vertices,16)[0]=="GRID_ALIGNED"
    for piece in a.pieces:
        brush=piece.to_brush()
        assert solid.analyze(brush).metrics
        assert "brushDef3" in Doom3MapExporter()._write_brush(brush,0)


@pytest.mark.parametrize("points",[
    [(0,0),(32,0),(32,32),(0,32)],
    [(0,0),(64,0),(64,32),(32,32),(32,64),(0,64)]])
def test_edit_contour(points):
    fp=footprint(points[::-1])
    fp.move_vertex("v0",fp.vertices[0].x,fp.vertices[0].y+16)
    section=Profile.custom(fp)
    fp.move_vertex("v0",fp.vertices[0].x,fp.vertices[0].y+16)
    assert section.points[0][1]==points[-1][1]+16
    assert section.normalized(16).signed_area>0 and fp.signed_area<0
    pieces=extrude(section,"Z",32,(0,0,0),16)
    assert len(pieces)==(1 if len(points)==4 else 2)
    assert all(not geo.intersects(a.to_brush(),b.to_brush()) for i,a in enumerate(pieces) for b in pieces[:i])


@pytest.mark.parametrize("pts",[
    [(0,0),(16,16)],[(0,0),(16,0),(16,0),(0,32)],
    [(0,0),(32,32),(0,32),(32,0)],[(0,0),(16,0),(32,0),(0,32)]])
def test_invalid(pts):
    with pytest.raises(ValueError):
        footprint(pts)


@pytest.mark.parametrize("delta",[(0,0,80),(0,0,64),(0,0,1),(16,0,0)])
def test_rejected(delta):
    p=scene()
    src=extract(p,["prism"])
    with pytest.raises(ValueError):
        PhysicalCommitService().prepare_xyz(p,["prism"],src,dict(vertex=0,delta=delta),16,None)
    assert revision(p)==src.version


@pytest.mark.parametrize("flag",["physical_locked","generation","physical_manual_divergence","anchor_origin"])
def test_protected(flag):
    p=scene()
    p.physical_world.objects[0].properties[flag]=True
    src=extract(p,["prism"])
    with pytest.raises(ValueError):
        validate_edit(p,src,reconstruct(src,0,(0,0,16)),16)


def test_move():
    p=scene()
    src=extract(p,["prism"])
    target=reconstruct(src,0,(0,0,16))
    assert set(src.vertices)-set(target.vertices)=={(0,0,0)}
    assert set(target.vertices)-set(src.vertices)=={(0,0,16)}
    assert target.pieces[0].surfaces==src.pieces[0].surfaces


def open_panel(w,family):
    w.construction.launch(Entry("Profile & extrude" if family=="section" else "Edit vertex",family))
    return w.construction.active


@pytest.mark.parametrize("family",["vertex","section"])
def test_inspector(editor,tmp_path,family):
    w=editor
    p=scene()
    p.physical_world.objects.append(create_manual_block("Other",(512,0,0,608,64,64),"other","textures/common/caulk"))
    w.document.replace_project(p)
    w.grid.set_value(16)
    w.workspace.spatial_view.setCurrentText("Orbital")
    v=w.construction.view
    v.frame_project()
    w.selection.set_selection(("prism",))
    before=revision(p)
    d=open_panel(w,family)
    if family=="section":
        d.kind.setCurrentText("Gabled")
        d.custom()
        d.fields["X"].setValue(192)
    else:
        d.fields["Z"].setValue(16)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    assert revision(p)==before and v._generation_preview
    w.grid.set_value(8)
    assert not d.accept_button.isEnabled() and not v._generation_preview
    w.grid.set_value(16)
    d.preview()
    w.construction.cancel()
    assert not v._generation_preview and revision(p)==before
    d=open_panel(w,family)
    if family=="section":
        d.kind.setCurrentText("Stepped")
        d.fields["X"].setValue(192)
    else:
        d.fields["Z"].setValue(16)
    d.preview()
    QTest.qWait(220)
    assert d.accept_button.isEnabled(),d.status.text()
    assert w.grab().save(str(tmp_path/(family+".png")))
    d.accept_button.click()
    stack=w.document.undo_stack
    assert stack.count()==1,d.status.text()
    after=revision(p)
    assert after!=before and not v._generation_preview
    assert p.physical_world.objects[1].name=="Other"
    store=DmdProjectStore()
    store.save(p,tmp_path/"new.dmd")
    assert revision(store.open(tmp_path/"new.dmd"))==after
    stack.undo()
    assert revision(p)==before
    stack.redo()
    assert revision(p)==after


def test_custom_sources():
    from dmd.gui.commands.vector_commands import CreateBrushAuthoredPathCommand
    from tests.test_post_m19_3_construction import spec,stage_layout
    p=stage_layout(DMDProject.new("Outline"),spec(),16)[0]
    obj=p.semantic_world.objects[0]
    section,axis,z=Profile.from_selection(p,obj.id)
    assert axis=="Z" and section.points==tuple(obj.footprint)
    cmd=CreateBrushAuthoredPathCommand(p,[(16,0,0),(16,32,0),(16,32,64)],True,"YZ",16,True)
    cmd.redo()
    snap=revision(p)
    section,axis,x=Profile.from_selection(p,cmd.record["id"])
    brush=extrude(section,axis,32,(x,0,0),16)[0].to_brush()
    assert solid.analyze(brush).metrics.bounds==(16,0,0,48,32,64)
    assert revision(p)==snap


def test_stale_and_occupied():
    p=scene()
    args=(profile("Gabled"),"Z",32,(256,0,0))
    target=propose(p,*args,16)
    p.physical_world.objects[0].name="New"
    before=revision(p)
    with pytest.raises(ValueError,match="changed"):
        PhysicalCommitService().prepare_profile(p,target,args,16,None)
    with pytest.raises(ValueError,match="Occupied"):
        propose(p,profile("Rectangle"),"Z",32,(0,0,0),16)
    assert revision(p)==before


def test_cross_view(editor):
    w=editor
    w.document.replace_project(scene())
    d=open_panel(w,"section")
    d.fields["X"].setValue(256)
    results=[]
    for view in ("Top","Free","Perspective","Orbital"):
        w.workspace.spatial_view.setCurrentText(view)
        assert not d.pending
        d.preview()
        assert d.pending,d.status.text()
        results.append(d.pending[0].pieces)
    assert all(p==results[0] for p in results)
    w.selection.set_selection(("prism",))
    assert not d.pending
    w.construction.cancel()


def test_touching_outline():
    with pytest.raises(ValueError,match="touch"):
        footprint([(0,0),(128,0),(128,128),(64,0),(0,128)])


def test_cube_cannot_bend():
    p=DMDProject.new("Box")
    p.physical_world.objects.append(create_manual_block("Box",(0,0,0,128,128,64),"box"))
    with pytest.raises(ValueError,match="bend"):
        reconstruct(extract(p,["box"]),0,(0,0,16))
