from dataclasses import replace
import pytest
from PySide6.QtCore import QSettings, Qt, QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.project.model import DMDProject
from dmd.project.layout_draft import Draft, generate, PATTERNS
from dmd.persistence import serialize_project, deserialize_project
from tests.test_post_m19_3_construction import launch


@pytest.mark.parametrize("pattern",PATTERNS)
def test_layout(pattern):
    p = DMDProject.new("Empty")
    before = serialize_project(p)
    spec = Draft(pattern)
    plan = generate(p,spec,16)
    assert serialize_project(p)==before and not plan.physical_world.objects
    assert plan.semantic_world==generate(p,spec,16).semantic_world
    assert plan.semantic_world.objects[0].footprint!=generate(p,replace(spec,seed=42),16).semantic_world.objects[0].footprint
    assert len(plan.semantic_world.relationships)=={'Linear':4,'Branched':6,'Hub':8,'Loop':8,'Perimeter path':6}[pattern]
    assert deserialize_project(serialize_project(plan)).semantic_world==plan.semantic_world
    rotated = generate(p,replace(spec,turn=1,x=16),16)
    for a,b in zip(plan.semantic_world.objects,rotated.semantic_world.objects):
        assert tuple((16-y,x) for x,y in a.footprint)==b.footprint
        assert all(not k%16 for pt in b.footprint for k in pt)
    with pytest.raises(ValueError):
        generate(plan,spec,16)


@pytest.mark.parametrize("spec",[Draft(x=1),Draft(size=0),Draft(x=32768),Draft(turn=4)])
def test_block(spec):
    with pytest.raises(ValueError):
        generate(DMDProject.new("Empty"),spec,16)


@pytest.fixture
def window(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=MainWindow(QSettings(str(tmp_path/'editor.ini'),QSettings.Format.IniFormat))
    w.document.autosave_timer.stop()
    w.show()
    app.processEvents()
    try:
        yield w
    finally:
        w.document.undo_stack.setClean()
        w.close()
        w.deleteLater()
        app.processEvents()


def test_design(window,tmp_path):
    w=window
    w.generate_layout_action.trigger()
    d=w.construction.active
    QTest.qWait(100)
    assert d.preview_data,d.status.text()
    assert not w.document.project.semantic_world.objects
    d.reject()
    assert not w.document.undo_stack.count()
    w.generate_layout_action.trigger()
    d=w.construction.active
    d.fields['pattern'].setCurrentText('Loop')
    d.preview(fit=True)
    QTest.qWait(100)
    pt=d.v.mapFromScene(d.bounds().center())
    QTest.mousePress(d.v.viewport(),Qt.LeftButton,pos=pt)
    QTest.mouseRelease(d.v.viewport(),Qt.LeftButton,pos=pt+QPoint(32,0))
    assert d.spec().x and d.preview_data
    w.grab().save(str(tmp_path/'design.png'))
    d.accept_button.click()
    p=w.document.project
    assert len(p.semantic_world.objects)==8 and not p.physical_world.objects
    w.document.undo_stack.undo()
    assert not p.semantic_world.objects and not p.decks
    w.document.undo_stack.redo()
    assert len(p.semantic_world.objects)==8


def test_handles(window,tmp_path):
    w=window
    w.construction.activate('Build')
    d=launch(w,'Parametric room')
    QTest.qWait(150)
    assert d.token,d.status.text()
    d.frame_preview()
    QTest.qWait(100)
    i,_,end,vec=next(d.handles.geometry())
    pt=end.toPoint()
    QTest.mousePress(d.v,Qt.LeftButton,pos=pt)
    QTest.mouseMove(d.v,pt+(vec*3).toPoint())
    QTest.mouseRelease(d.v,Qt.LeftButton,pos=pt+(vec*3).toPoint())
    assert d.origin[i] and d.token,d.status.text()
    assert d.origin[i]==d.handles.fields[i].value()
    d.handles.fields[2].setValue(64)
    d.preview()
    assert d.origin[2]==64 and d.token
    turn=list(d.handles.geometry())[-1][2]
    QTest.mouseClick(d.v,Qt.LeftButton,pos=turn.toPoint())
    assert d.turn.currentIndex()==1
    w.grab().save(str(tmp_path/'handles.png'))
    d.accept_button.click()
    assert w.document.project.physical_world.objects
    w.document.undo_stack.undo()
    assert not w.document.project.physical_world.objects


def test_manual_edit(window):
    from dmd.gui.commands.vector_commands import MoveVectorObjectCommand
    w=window
    w.generate_layout_action.trigger()
    w.construction.active.commit()
    p=w.document.project
    o=p.semantic_world.objects[0]
    first=o.footprint
    w.document.push(MoveVectorObjectCommand(p,o.id,16,0,w.document.notify_content_changed))
    assert o.footprint!=first
    w.document.undo_stack.undo()
    assert p.semantic_world.objects[0].footprint==first


def test_prefab(window):
    from tests.test_m20_3_1 import rooms,pair
    from dmd.gui.commands.network import prefab
    p,(a,b)=rooms((0,0,0),(512,0,0))
    p=pair(p,a,b)
    text=prefab(p,a,'Test','Assemblies')
    window.construction.activate('Build')
    d=launch(window,'Networks & prefabs')
    d.operation.setCurrentIndex(1)
    d.text=text
    d.preview()
    assert d.token,d.status.text()
    first=d.token[1].wireframes
    for field,n in zip(d.handles.fields,(64,128,32)):
        field.setValue(n)
    d.preview()
    assert d.token,d.status.text()
    second=d.token[1].wireframes
    assert len(first)==len(second)>1
    for u,v in zip(first,second):
        assert set(tuple(a+b for a,b in zip(pt,(64,128,32))) for pt in u.vertices)==set(v.vertices)
    d.reject()
    assert not window.document.undo_stack.count()


def test_controls(window):
    w=window
    w.construction.activate('Build')
    c=w.construction
    c.group.setCurrentText('Connections')
    assert c.list.count()>1 and sum(not c.list.item(i).isHidden() for i in range(c.list.count()))==1
    c.group.setCurrentIndex(0)
    d=launch(w,'Parametric room')
    d.handles.fields[0].setValue(7)
    d.preview()
    assert not d.token and not d.accept_button.isEnabled()
    d.reject()
    assert launch(w,'Attach module').handles is None


def test_stale(window):
    w=window
    w.generate_layout_action.trigger()
    d=w.construction.active
    assert d.preview_data
    w.grid.set_value(8)
    assert not d.preview_data and not d.accept_button.isEnabled()
    d.preview()
    w.document.replace_project(DMDProject.new("Other"))
    assert w.construction.active is None and not w.document.project.semantic_world.objects


def test_margin(window):
    from tests.test_m20_3_1 import rooms
    p,_=rooms((0,0,0))
    window.document.replace_project(p)
    window.construction.activate("Build")
    dialog=launch(window,"Parametric room")
    assert not dialog.token
    dialog.handles.fields[0].setValue(1024)
    dialog.preview()
    assert dialog.token,dialog.status.text()
    dialog.reject()
    assert len(p.physical_world.objects)==1


def test_same_slots_distinct_navigation():
    from dmd.core.generative.architecture_patterns import compose
    path,loop=[compose(name,'Functional',320,128,17) for name in ('Perimeter path','Loop')]
    assert path.rooms==loop.rooms and loop.passages[:-1]==path.passages
    assert len(set(w for a,b,w in loop.passages))==2
    assert compose('Linear','Classic',320,128,17).name!=compose('Linear','Functional',320,128,17).name
