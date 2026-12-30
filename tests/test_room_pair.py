from copy import deepcopy
import pytest
from PySide6.QtWidgets import QMessageBox
from tests.test_post_m19_3_construction import editor,spec,stage_layout,DMDProject,serialize_project,deserialize_project
from dmd.gui.commands.room_pair import RoomPairCommand,ProjectSpatialGeometry,create_box_brush
from dmd.gui.commands.clipboard_commands import PasteGeometryCommand


def pair(offset):
    p=stage_layout(DMDProject.new('Pair'),spec(),16)[0]
    a=p.physical_world.objects[0]
    PasteGeometryCommand(p,{'physical':[a]},offset).redo()
    return p,[o.id for o in p.physical_world.objects]


@pytest.mark.parametrize('offset',[(480,0,0),(0,-480,0)])
@pytest.mark.parametrize('op',['Joint','Connect'])
def test_pair(offset,op):
    p,ids=pair(offset)
    before=deepcopy(p.physical_world)
    c=RoomPairCommand(p,ids[::-1],op,16,None)
    assert p.physical_world==before
    c.redo()
    geo=ProjectSpatialGeometry()
    if op=='Connect':
        assert len(p.physical_world.objects)==3
        passage=create_box_brush(288,128,0,512,192,112) if offset[0] else create_box_brush(128,-192,0,192,32,112)
        assert not any(geo.intersects(passage,b) for b in p.physical_world.brushes())
    else:
        a,b=[geo.bounds(o.brushes[0]) for o in p.physical_world.objects]
        assert a.max_x==b.min_x==400 if offset[0] else a.min_y==b.max_y==-80
    saved=serialize_project(p)
    assert serialize_project(deserialize_project(saved))==saved
    c.undo()
    assert p.physical_world==before
    c.redo()
    assert serialize_project(p)==saved


def test_ui(editor,monkeypatch):
    w=editor
    p,ids=pair((480,0,0))
    w.document.replace_project(p)
    w.grid.set_value(16)
    w.construction.activate('Design')
    assert w.construction.right_stack.currentWidget() is w.tools_panel
    w.desktop.toggle.click()
    assert w.construction.right_stack.currentWidget() is w.desktop.summary
    w.construction.activate('Build')
    assert w.construction.right_stack.currentWidget() is w.desktop.build_options
    w.selection.set_selection(tuple(ids))
    monkeypatch.setattr(QMessageBox,'question',lambda *_: QMessageBox.Cancel)
    w.construction.view.pair_requested.emit('Joint')
    assert w.construction.active.accept_button.isEnabled()
    w.construction.cancel()
    assert w.document.undo_stack.count()==0
    monkeypatch.setattr(QMessageBox,'question',lambda *_: QMessageBox.Yes)
    from PySide6.QtWidgets import QMenu
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QContextMenuEvent
    def choose(menu,point):
        options={a.text():a for a in menu.actions()}
        assert 'Align Rooms' in options
        return options['Connect Rooms']
    class TestMenu(QMenu):
        def exec(self,point):
            return choose(self,point)
    monkeypatch.setattr('dmd.gui.viewports.opengl.QMenu',TestMenu)
    events=[]
    w.construction.view.pair_requested.connect(events.append)
    w.construction.view.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse,QPoint(30,30),QPoint(30,30)))
    assert events==['Connect']
    assert w.document.undo_stack.count()==0
    w.construction.active.accept_button.click()
    assert w.document.undo_stack.count()==1,w.statusBar().currentMessage()
    w.document.undo_stack.undo()
    assert len(p.physical_world.objects)==2


def test_blocked():
    from dmd.project.physical_editing import create_manual_block
    p,ids=pair((480,0,0))
    p.physical_world.objects.append(create_manual_block('Obstacle',(352,144,0,416,160,48)))
    for op in ('Joint','Connect'):
        with pytest.raises(ValueError):
            RoomPairCommand(p,ids,op,16,None)
