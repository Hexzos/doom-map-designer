import pytest
from PySide6.QtTest import QTest
from tests.test_post_m19_3_construction import editor, launch
from tests.test_post_m19_3_orbital import orbital


@pytest.mark.parametrize("title,role", [("Flat ceiling drop","CEILING"),("Flat floor platform","FLOOR")])
def test_profile_visibility(editor,title,role):
    w=editor
    p=w.document.project
    v=orbital(w)
    w.selection.set_selection((p.physical_world.objects[0].id,))
    d=launch(w,title)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    d.accept_button.click()
    QTest.qWait(180)
    obj=p.physical_world.objects[0]
    ids=[i for i,r in zip(obj.properties["brush_ids"],obj.properties["brush_roles"]) if r==role]
    assert len(ids)==2
    assert all(((obj.id,i) in v._ghosts)==(role=="CEILING") for i in ids)
    w.document.undo_stack.undo()
    assert len(p.physical_world.objects[0].brushes)==6


def test_precision_handoff(editor):
    w=editor
    v=orbital(w)
    v._orbit(30,10)
    pose=(v.camera.yaw,v.camera.pitch,v.camera.target)
    w.workspace_actions["BRUSH"].trigger()
    from PySide6.QtCore import Qt
    items=w.construction.list
    w.construction.launch(next(items.item(i).data(Qt.ItemDataRole.UserRole) for i in range(items.count()) if items.item(i).text()=="Polyline & extrude"))
    assert w.workspace.brush_view.currentText()=="Top"
    assert w.workspace.views["BRUSH"]._authored_path is not None
    w.construction.physical.trigger()
    assert v.view_mode.value=="Orbital"
    assert (v.camera.yaw,v.camera.pitch,v.camera.target)==pose
