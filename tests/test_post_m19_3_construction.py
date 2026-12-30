"""Approved post-M19.3 controls. All writable evidence belongs to tmp_path."""
from dataclasses import replace

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.gui.construction import catalog
from dmd.gui.main_window import MainWindow
from dmd.persistence import serialize_project, deserialize_project
from dmd.project.model import DMDProject
from dmd.project.modular import KINDS
from dmd.project.modular_layout import Layout, stage_layout, regenerate_layout


def spec(route='ROOM', seed=0):
    return Layout('default',route,seed,0,0,320,96,192,16,128)


@pytest.mark.parametrize('route,delta', [('LINE',(448,0)),('WEST',(-448,0)),
    ('NORTH',(0,448)),('SOUTH',(0,-448))])
def test_explicit_exit(route,delta):
    project = DMDProject.new('Test')
    layout = spec(route,1)
    built,_,_,frame = stage_layout(project,layout,16)
    assert not project.decks and not project.physical_world.objects
    assert stage_layout(project,layout,16)[3]==frame
    first,corridor,last = built.semantic_world.objects
    assert tuple(last.footprint[0])==delta
    assert {frozenset((o['source_semantic_id'],o['target_semantic_id']))
            for o in built.physical_world.openings}=={
        frozenset((first.id,corridor.id)),frozenset((corridor.id,last.id))}
    assert len(built.semantic_world.relationships)==len(built.physical_world.openings)==2
    saved=deserialize_project(serialize_project(built))
    assert saved.physical_world.openings==built.physical_world.openings
    saved.semantic_world.objects[0].name='Local edit'
    with pytest.raises(ValueError,match='differs'):
        regenerate_layout(saved,layout,16)


def test_single_module_is_not_a_connector():
    p=stage_layout(DMDProject.new('Native'),spec(),16)[0]
    assert not p.physical_world.openings and len(p.physical_world.brushes())==6
    with pytest.raises(ValueError,match='empty project'):
        stage_layout(p,spec('LINE'),16)
    assert len(regenerate_layout(p,spec('NORTH'),16)[0].physical_world.openings)==2
    with pytest.raises(ValueError):
        stage_layout(DMDProject.new('invalid'),replace(spec(),size=16),16)


def test_catalog_matches_registered_patterns():
    entries=list(catalog())
    assert len(entries)==len({e.title for e in entries})
    assert {e.preset for e in entries if e.family=='modular'}==set(KINDS)


@pytest.fixture
def editor(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=MainWindow(QSettings(str(tmp_path/'editor.ini'),QSettings.Format.IniFormat))
    w.document.autosave_timer.stop()
    w.document.replace_project(stage_layout(DMDProject.new('Test'),spec(),16)[0])
    w.show()
    w.construction.physical.trigger()
    app.processEvents()
    try:
        yield w
    finally:
        w.document.undo_stack.setClean()
        w.close()
        w.deleteLater()
        app.processEvents()


def launch(w,title):
    c=w.construction
    c.launch(next(e for e in catalog() if e.title==title))
    return c.active


@pytest.mark.parametrize('title,role',[('Flat ceiling drop','CEILING'),('Flat floor platform','FLOOR')])
def test_profile_first_and_selection_first(editor,title,role):
    w=editor
    p=w.document.project
    owner=p.physical_world.objects[0]
    before=serialize_project(p)
    w.selection.clear()
    d=launch(w,title)
    assert not d.accept_button.isEnabled() and d.components.count()==1
    d.components.setCurrentIndex(0)
    assert d.preview_button.isEnabled()
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    assert role in d.components.currentText()
    w.workspace_actions['BRUSH'].trigger()
    assert not w.construction.active and not w.generation.session.preview_frame
    assert serialize_project(p)==before and not w.document.undo_stack.count()
    w.selection.set_selection((owner.id,))
    d=launch(w,title)
    assert d.accept_button.isEnabled()
    d.accept_button.click()
    assert w.document.undo_stack.count()==1
    w.document.undo_stack.undo()
    assert serialize_project(p)==before


@pytest.mark.parametrize('title',['Rectangular duct','Fixture housing','Frame','Wall element',
                                  'Solid pipe / Octagon X','Solid pipe / Octagon Y','Solid pipe / Octagon'])
def test_detail_presets(editor,title):
    w=editor
    p=w.document.project
    w.selection.set_selection((p.physical_world.objects[0].id,))
    before=serialize_project(p)
    d=launch(w,title)
    if title in ('Rectangular duct','Fixture housing'):
        d.fields['z'].setValue(176)
    elif title.startswith('Solid pipe'):
        d.fields['z'].setValue(64)
    d.preview()
    assert d.accept_button.isEnabled(),d.status.text()
    w.grid.set_value(32)
    assert not d.accept_button.isEnabled()
    w.construction.cancel()
    assert not w.generation.session.preview_frame and serialize_project(p)==before


def test_context_and_keyboard(editor):
    w=editor
    c=w.construction
    c.search.setText('Stairs')
    item=next(c.list.item(i) for i in range(c.list.count()) if c.list.item(i).text()=='Stairs')
    c.list.setCurrentItem(item)
    QTest.keyClick(c.list,Qt.Key.Key_Return)
    assert c.active.fields['pattern'].currentData()=='STAIRS'
    assert c.repeat.isHidden()
    c.views.activated.emit(1)
    assert not c.active and w.workspace.current=='BRUSH'
    assert w.tools_panel.brush_tabs.count()>=4
    assert w.workspace.views['BRUSH'].selection is w.selection
    assert w.workspace.views['3D'].selection_service is w.selection
    w.workspace.brush_mode.setCurrentText('VERTEX')
    c.views.activated.emit(0)
    assert w.selection.mode.value=='OBJECT'
    assert not w.document.undo_stack.count()
