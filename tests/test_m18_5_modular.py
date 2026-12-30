from pathlib import Path
from copy import deepcopy
from dataclasses import replace
import runpy
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.core.deck import Deck
from dmd.project.model import DMDProject,PhysicalObject
from dmd.project.modular import Modular,KINDS
from dmd.project.modular_layout import Layout,stage_layout,ROUTES
from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.generative.contracts import SemanticScope
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.persistence import serialize_project,deserialize_project
from dmd.core.geometry import create_box_brush
from dmd.project.physical_commit import PhysicalCommitService

support=runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))



def generate(p,kind,source='room:r',grid=16,**kw):
    r=GeneratorRegistry()
    r.register(Modular())
    s=GenerationPreviewSession(r)
    g=s.generate(p,'dmd.modular','1.0.0',dict(pattern=kind,**kw),grid_step=grid,
        scope=SemanticScope.SELECTED,deck_id=p.semantic_world.get(source).deck_id,source_ids=(source,))
    return s,g


@pytest.mark.parametrize('kind',KINDS)
def test_patterns(kind):
    a=support['scenario']({'ACCESS':'F03','INDUSTRIAL':'F02'}.get(kind,'F01'))
    p=a.project
    before=deepcopy(p)
    grid=8 if kind=='ACCESS' else 16
    kw=dict(axis='Y' if kind=='INDUSTRIAL' else 'X',anchor='FREE' if kind.startswith('OCTAGON') else 'FLOOR')
    s,g=generate(p,kind,a.source_id,grid,**kw)
    assert s.prepare_preview(g.id,p,grid_step=grid),g.result.diagnostics
    assert p==before and g.result.candidates==generate(p,kind,a.source_id,grid,**kw)[1].result.candidates
    service=PhysicalCommitService()
    result=service.commit(p,service.propose_generation(p,g,s._current(p,grid,None)))
    assert len(result.physical_ids)==1 and p.physical_world.openings==before.physical_world.openings
    assert serialize_project(deserialize_project(serialize_project(p)))==serialize_project(p)


@pytest.mark.parametrize('kind,kw',[('STAIRS',dict(rise=12)),('STAIRS',dict(height=192)),('L_STAIRS',dict(height=16)),
    ('PILLARS',dict(pitch=16)),('PILLARS',dict(x=17)),('PILLARS',dict(anchor='WALL_Y_MIN')),
    ('FRAMES',dict(count=6)),('FRAMES',dict(passage=64)),('WALKWAY',dict(count=1)),
    ('OCTAGON',dict(thickness=32,anchor='FREE')),('ACCESS',{}),('INDUSTRIAL',{})])
def test_invalid(kind,kw):
    p=support['scenario']('F01').project
    s,g=generate(p,kind,**kw)
    assert not s.prepare_preview(g.id,p,grid_step=16)


def test_clearance_and_tampering():
    p=support['scenario']('F01').project
    s,g=generate(p,'FRAMES')
    bad=s.lifecycle.create(replace(g.result,candidates=g.result.candidates[:-1]),g.origin)
    assert not s.prepare_preview(bad.id,p,grid_step=16)
    p.physical_world.objects.append(PhysicalObject('ob','ob','BRUSH_GROUP',(create_box_brush(48,64,0,64,80,32),)))
    s,g=generate(p,'FRAMES')
    assert not s.prepare_preview(g.id,p,grid_step=16)


def empty():
    p=DMDProject.new('Layout')
    p.add_deck(Deck('d','Deck',0))
    return p


@pytest.mark.parametrize('route',ROUTES)
def test_layout(route):
    p=empty()
    spec=Layout('d',route,1,0,0,160,96,160,16,128)
    staged,_,_,frame=stage_layout(p,spec,16)
    assert not p.semantic_world.objects and frame==stage_layout(p,spec,16)[3]
    assert len(staged.physical_world.openings)==2*len(ROUTES[route])
    assert serialize_project(deserialize_project(serialize_project(staged)))==serialize_project(staged)
    with pytest.raises(ValueError):stage_layout(staged,spec,16)
    with pytest.raises(ValueError):stage_layout(p,replace(spec,width=40),16)


@pytest.mark.parametrize('layout',[False,True])
def test_dialog(layout, tmp_path):
    out = tmp_path
    app=QApplication.instance() or QApplication([])
    w=MainWindow(QSettings(str(out/'test.ini'),QSettings.Format.IniFormat))
    w.document.autosave_timer.stop()
    p=empty() if layout else support['scenario']('F01').project
    w.document.replace_project(p)
    w.grid.set_value(16)
    w.show()
    if not layout:w.selection.set_selection(('room:r',))
    before=deepcopy(p)
    try:
        w.show_modular()
        d=w.structural_elements_dialog
        if layout:d.mode.setCurrentIndex(2)
        else:
            d.fields['pattern'].setCurrentIndex(KINDS.index('ELEVATED'))
            assert d.fields['headroom'].value()==80
            d.fields['height'].setValue(48)  # 128-unit room, 80 units standing clearance
        d.preview()
        assert d.accept_button.isEnabled(),d.status.text()
        assert p==before and w.document.undo_stack.count()==0
        QTest.qWait(100)
        d.grab().save(str(out/f'dialog-{layout}.png'))
        w.workspace.views['3D'].grabFramebuffer().save(str(out/f'preview-{layout}.png'))
        d.fields['x'].setValue(48)
        assert not d.accept_button.isEnabled()
        d.preview()
        d.commit()
        assert p!=before,d.status.text()
        after=deepcopy(p)
        w.document.undo_stack.undo()
        assert p==before
        w.document.undo_stack.redo()
        assert p==after
        if not layout:
            group=next(o for o in p.physical_world.objects if o.properties.get('generation'))
            w.selection.set_selection((group.id,))
            w.show_modular()
            d=w.structural_elements_dialog
            d.mode.setCurrentIndex(1)
            d.preview()
            assert d.accept_button.isEnabled(),d.status.text()
            d.commit()
            assert len(p.physical_world.brushes())==len(after.physical_world.brushes())
    finally:
        w.document.undo_stack.setClean()
        w.hide()
        w.deleteLater()
        app.processEvents()

@pytest.mark.parametrize('kind,values',[
 ('BEAMS',dict(x=8,y=32,z=32,axis='Y',anchor='WALL_X_MIN')),
 ('PILLARS',dict(x=8,y=32,z=32,width=16,repeat='ACROSS',anchor='WALL_X_MIN')),
 ('OCTAGON',dict(anchor='FREE')),('L_STAIRS',dict(x=352,reverse=1)),
 ('STAIRS',dict(y=352,axis='Y',reverse=1))])
def test_wall_grid_and_heading(kind,values):
    p=support['scenario']('F01').project
    s,g=generate(p,kind,grid=8,**values)
    assert s.prepare_preview(g.id,p,grid_step=8),g.result.diagnostics
    s.cancel(g.id)
    assert s.preview_frame is None


def test_reservations_grid_and_invalidated_project():
    from dmd.core.connector_placement import ConnectorReservation,PlannedConnectorType
    from dmd.core.deck_import import LayoutBounds2D
    p=support['scenario']('F01').project
    s,g=generate(p,'PILLARS')
    p.physical_world.objects.append(PhysicalObject('ob','ob','BRUSH_GROUP',(create_box_brush(32,32,0,48,48,16),)))
    assert not s.prepare_preview(g.id,p,grid_step=16)
    p=support['scenario']('F01').project
    reservation=ConnectorReservation('reserved',PlannedConnectorType.LIFT_SHAFT,LayoutBounds2D(32,48,32,48),0,128,'a','b','COMMITTED')
    g=s.generate(p,'dmd.modular','1.0.0',{},scope=SemanticScope.SELECTED,deck_id='deck:d',source_ids=('room:r',),grid_step=16,connector_reservations=(reservation,))
    assert not g.result.valid

def test_new_project_and_deck_region():
    p=DMDProject.new('Blank')
    spec=Layout('default','L',0,0,0,160,96,160,16,128,256)
    staged=stage_layout(p,spec,16)[0]
    assert not p.decks and all(o.base_z==256 for o in staged.semantic_world.objects)
    p.add_deck(staged.decks[0])
    assert stage_layout(p,spec,16)[3].wireframes

def test_regenerate_layout_roundtrip_and_protect_edits():
    from dmd.project.modular_layout import regenerate_layout
    spec=Layout('d','L',1,0,0,160,96,160,16,128)
    built=stage_layout(empty(),spec,16)[0]
    p=deserialize_project(serialize_project(built))
    updated=regenerate_layout(p,replace(spec,route='U'),16)[0]
    assert len(updated.physical_world.openings)==6
    p.semantic_world.objects[0].name='Edited'
    with pytest.raises(ValueError):regenerate_layout(p,spec,16)
