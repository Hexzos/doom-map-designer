from copy import deepcopy
from time import perf_counter
import json
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from dmd.gui.opening_markers import projected
from dmd.project.model import DMDProject
from tests.test_post_m19_3_construction import editor, launch
from tests.test_post_m19_3_layout_placement import site, layout, stage_layout
from tests.test_post_m19_3_spatial_context import orient


def click(widget, point=None):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, **({'pos':point} if point else {}))


@pytest.mark.parametrize('angle',[0,90,180,270])
def test_cardinal(angle):
    p=stage_layout(DMDProject.new('test'),layout(rotation=angle),16)[0]
    a,b=p.physical_world.openings
    assert [a['width'],a['height']]==[64,128]
    x,y=[(b['bounds'][i]-a['bounds'][i]) for i in range(2)]
    assert (x,y)==[(128,0),(0,128),(-128,0),(0,-128)][angle//90]


def test_visual(editor,tmp_path):
    w=editor
    w.document.replace_project(DMDProject.new("Modular"))
    w.grid.set_value(16)
    v=w.construction.view
    stack=w.document.undo_stack
    def shot(name):
        QTest.qWait(140)
        assert w.grab().save(str(tmp_path/(name+'.png')))
    orient(w,"Orbital")
    d=launch(w,'L route')
    assert d.accept_button.isEnabled(),d.status.text()
    v.camera.distance=1450
    v.camera.target=(0,0,0)
    QTest.qWait(120)
    click(v,v._project((0,0,0)).toPoint())
    assert d.accept_button.isEnabled(),d.status.text()
    shot("01-layout")
    click(d.turn)
    assert d.fields['rotation'].currentData()==90 and d.accept_button.isEnabled(),d.status.text()
    shot("02-rotated")
    click(d.accept_button)
    assert stack.count()==1
    v.frame_project()
    shot("03-built")
    before=deepcopy(w.document.project.physical_world)
    assert len(before.openings)==4
    d=launch(w,"Access")
    shot("04-passages")
    markers=list(projected(v))
    assert len(markers)==4
    point=markers[0][1].center().toPoint()
    click(v,point)
    assert d.accept_button.isEnabled(),d.status.text()
    shot("05-frame")
    d.pick_passage([0,1])
    assert not d.accept_button.isEnabled() and not v._generation_preview
    shot("06-ambiguous")
    w.construction.cancel()
    assert not v.passages and w.document.project.physical_world==before
    shot("07-cancel")
    d=launch(w,"Access")
    click(v,point)
    assert d.accept_button.isEnabled(),d.status.text()
    click(d.accept_button)
    assert stack.count()==2 and w.document.project.physical_world.openings==before.openings
    shot("08-accepted")
    stack.undo()
    assert w.document.project.physical_world==before
    shot("09-undo")
    stack.redo()
    assert stack.index()==2
    shot("10-redo")


@pytest.mark.parametrize("mode",["Perspective","Top","Front","Left","Right"])
def test_passage_views(editor,site,mode):
    w=editor
    w.document.replace_project(site)
    w.grid.set_value(16)
    d=launch(w,'Access')
    orient(w,mode)
    v=w.construction.view
    v.frame_project()
    QTest.qWait(100)
    markers=list(projected(v))
    assert len(markers)==2
    pt=markers[0][1].center().toPoint()
    click(v,pt)
    if markers[1][1].contains(pt):
        assert not d.accept_button.isEnabled()
        assert "Overlapping" in d.status.text()
    else:
        assert d.accept_button.isEnabled(),d.status.text()
    w.construction.cancel()
