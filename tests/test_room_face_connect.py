from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tests.test_room_pair import editor,pair,serialize_project


def test_group_face_connect(editor,monkeypatch):
    w=editor
    p,ids=pair((480,0,0))
    w.document.replace_project(p)
    w.grid.set_value(16)
    v=w.construction.view
    w.workspace.spatial_view.setCurrentText("Perspective")
    from PySide6.QtWidgets import QMenu
    from PySide6.QtGui import QContextMenuEvent
    class FaceMenu(QMenu):
        def exec(self,point):
            action=next(a for a in self.actions() if a.text()=="Select Faces")
            action.trigger()
            return action
    with monkeypatch.context() as patch:
        patch.setattr('dmd.gui.viewports.opengl.QMenu',FaceMenu)
        center=v.rect().center()
        v.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse,center,v.mapToGlobal(center)))
    assert v.selection_mode=="FACE"
    before=serialize_project(p)
    for yaw,shift in [(-90,Qt.NoModifier),(90,Qt.ShiftModifier)]:
        v.camera.position=(400,160,96)
        v.camera.yaw=yaw
        v.camera.pitch=0
        v.update()
        QTest.qWait(140)
        QTest.mouseClick(v,Qt.LeftButton,shift,v.rect().center())
    assert len(w.selection.selected_components)==2
    v.pair_requested.emit("Connect")
    d=w.construction.active
    assert d.accept_button.isEnabled(),d.status.text()
    assert serialize_project(p)==before
    first,second=w.selection.selected_components
    from dataclasses import replace
    w.selection.select_component(replace(first,topology_index=0))
    assert not d.accept_button.isEnabled()
    w.selection.select_component(second,additive=True)
    d.preview()
    assert not d.accept_button.isEnabled()
    w.selection.select_component(first)
    w.selection.select_component(second,additive=True)
    d.preview()
    d.accept_button.click()
    assert len(p.physical_world.objects)==3
    w.document.undo_stack.undo()
    assert serialize_project(p)==before
