from copy import deepcopy
import pytest
from PySide6.QtTest import QTest
from tests.test_fg import window
from tests.test_fg_fix import separated


@pytest.mark.parametrize('origin',['ROOM','CORRIDOR'])
def test_single(window,tmp_path,origin):
    w=window
    p=separated()
    w.document.replace_project(p)
    w.selection.select(origin)
    assert w.desktop.connect_pair.isVisible()
    w.desktop.connect_pair.click()
    d=w.construction.active
    assert d.token and d.ids==('ROOM','CORRIDOR')
    d.fields[0].setValue(80)
    assert not d.accept_button.isEnabled()
    QTest.qWait(450)
    assert d.token and d.token[2]['width']==80
    w.grab().save(str(tmp_path/'preview.png'))
    assert not w.document.undo_stack.count()
    d.fields[0].setValue(256)
    QTest.qWait(350)
    assert not d.token and not d.accept_button.isEnabled()
    d.fields[0].setValue(64)
    d.reject()
    QTest.qWait(300)
    assert not w.document.undo_stack.count()
    assert p.semantic_world.get('CORRIDOR').footprint==separated().semantic_world.get('CORRIDOR').footprint


def test_target(window):
    w=window
    p=separated()
    other=deepcopy(p.semantic_world.get('ROOM'))
    other.name=other.id='West'
    other.footprint=tuple((208-x,y) for x,y in other.footprint)
    p.semantic_world.objects.insert(0,other)
    w.document.replace_project(p)
    w.selection.select('CORRIDOR')
    w.connection_action.trigger()
    d=w.construction.active
    assert d.target.count()==2 and d.token and d.ids[0]=='ROOM'
    d.target.setCurrentIndex(1)
    d.choose_target()
    assert d.token and d.ids[0]=='West'
    d.accept_button.click()
    assert w.document.undo_stack.count()==1
    w.document.undo_stack.undo()
    assert p.semantic_world.get('CORRIDOR').footprint==separated().semantic_world.get('CORRIDOR').footprint
