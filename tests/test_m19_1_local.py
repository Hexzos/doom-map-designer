import json
import runpy
from copy import deepcopy
from pathlib import Path
from time import perf_counter

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.project.wall_shaping import WallThickness
from dmd.persistence import DmdProjectStore
from dmd.project.structural_replacement import structural_target

s=runpy.run_path(str(Path(__file__).with_name('test_m18_3_wall_shaping.py')))
app=s['app']


def generate(p,key,depth=8,grid=8):
    registry=s['GeneratorRegistry']()
    registry.register(WallThickness())
    session=s['GenerationPreviewSession'](registry)
    g=session.generate(p,'dmd.wall_thickness','1.0.0',dict(depth=depth),
        grid_step=grid,**s['request'](p,key))
    return session,g


@pytest.mark.parametrize('depth',[0,-1,7,512])
def test_bad_dimension(depth):
    p=s['support']['scenario']('F01').project
    before=deepcopy(p)
    assert not generate(p,s['selection'](p),depth)[1].result.valid
    assert p==before


def test_opening_and_manual():
    p=s['support']['scenario']('F03').project
    key=s['selection'](p,owner='semantic:corridor-a')
    _,g=generate(p,key)
    assert not g.result.valid and any('occupies' in d.message for d in g.result.diagnostics)
    structural_target(p,key)[0].properties['physical_manual_divergence']=True
    with pytest.raises(ValueError):structural_target(p,key)


@pytest.mark.parametrize('fixture,owner,resize',[
    ('F01','room:r',True),('F02','room:r',False),
    ('F03','semantic:room-a',False),('F03','semantic:corridor-a',False),
    ('F03','semantic:room-a',True)])
def test_context(app,fixture,owner,resize,tmp_path):
    out = tmp_path
    w=MainWindow(QSettings(str(out/'tests.ini'),QSettings.Format.IniFormat))
    w.document.autosave_timer.stop()
    p=s['support']['scenario']('F01' if fixture=='F02' else fixture).project
    if fixture=='F02':
        from dmd.project.physical_commit import CommitScope, PhysicalCommitService
        p.physical_world.objects.clear()
        room=p.semantic_world.objects[0]
        room.kind='CORRIDOR'
        room.footprint=((0,0),(512,0),(512,128),(0,128))
        room.generated_object_ids.clear()
        room.properties.pop('physical_revision',None)
        service=PhysicalCommitService()
        service.commit(p,service.propose(p,scope=CommitScope.READY_OBJECTS))
    w.document.replace_project(p)
    w.grid.set_value(8)
    w.show()
    before=deepcopy(p)
    key=s['selection'](p,wall=(3 if fixture=='F03' else 2) if resize else (2 if fixture=='F02' else 0),owner=owner)
    group,index,_=structural_target(before,key)
    label=fixture+owner.replace(':','-')+str(resize)
    activate=w.show_wall_thickness if resize else w.show_wall_shaping
    try:
        for cancel in [True,False]:
            w.selection.set_selection(tuple(o.id for o in p.physical_world.objects))
            activate()
            d=w.floor_ceiling_dialog
            assert d.components.currentIndex()==-1
            d.components.setFocus()
            d.components.showPopup()
            view=d.components.view()
            model_index=d.components.model().index(d.context.entries[key],0)
            view.scrollTo(model_index)
            view.setCurrentIndex(model_index)
            QTest.keyClick(view,Qt.Key.Key_Return)
            assert d.components.currentData()==key
            if fixture=='F02':
                assert not d.accept_button.isEnabled() and 'rectangular' in d.status.text()
                d.reject()
                assert p==before
                return
            assert d.accept_button.isEnabled(),d.status.text()
            if not resize:
                d.fields['width'].setValue(32)
                d.fields['offset_horizontal'].setValue(48)
            else:
                d.fields['depth'].setValue(16)
            assert not d.accept_button.isEnabled()
            QTest.qWait(420)
            assert d.accept_button.isEnabled(),d.status.text()
            assert before==p
            if cancel:
                d.grab().save(str(out/(label+'.png')))
                w.workspace.views['3D'].grabFramebuffer().save(str(out/(label+'-3d.png')))
                QTest.keyClick(d,Qt.Key.Key_Escape)
                assert p==before and not w.document.undo_stack.count()
                assert w.generation.session.preview_frame is None
            else:
                QTest.mouseClick(d.accept_button,Qt.MouseButton.LeftButton)
        assert w.document.undo_stack.count()==1,d.status.text()
        assert p.physical_world.openings==before.physical_world.openings
        objs={o.id:o for o in p.physical_world.objects}
        for obj in before.physical_world.objects:
            if obj.id!=group.id:assert objs[obj.id]==obj
        new=objs[group.id]
        for i,bid in enumerate(group.properties['brush_ids']):
            if i!=index:assert new.brushes[new.properties['brush_ids'].index(bid)]==group.brushes[i]
        if resize:
            assert new.properties['brush_ids']==group.properties['brush_ids']
            a,b=group.brushes[index],new.brushes[index]
            assert a.surfaces==b.surfaces and sum(x!=y for x,y in zip(a.planes,b.planes))==1
        assert group.id in s['PhysicalCommitService']._manual_conflicts(p,[owner])
        structural_target(p,(group.id,new.properties['structural_replacement']['installed_brush_ids'][0]))
        after=deepcopy(p)
        w.document.undo_stack.undo()
        assert p==before
        w.document.undo_stack.redo()
        assert p==after
        file=out/(label+'.dmd')
        store=DmdProjectStore()
        store.save_as(p,file)
        assert s['serialize_project'](store.open(file))==s['serialize_project'](p)
    finally:
        w.document.undo_stack.setClean()
        w.hide()
        w.deleteLater()
        app.processEvents()
