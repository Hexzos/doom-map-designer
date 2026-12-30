from copy import deepcopy
from pathlib import Path
import runpy
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.project.structural_wall_placement import wall_element_parameters
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.core.generative.spatial import SpatialQueries,ConstraintState
from dmd.persistence import serialize_project,deserialize_project

s=runpy.run_path(str(Path(__file__).with_name('test_m18_4_structural_elements.py')))
app=s['app'];support=s['support']
w=runpy.run_path(str(Path(__file__).with_name('test_m18_3_wall_shaping.py')))


@pytest.mark.parametrize('wall',range(4))
@pytest.mark.parametrize('orientation',('HORIZONTAL','VERTICAL'))
def test_wall_orientations_are_supported_additive_and_deterministic(wall,orientation):
    p=support['scenario']('F01').project;before=deepcopy(p);target=w['selection'](p,wall)
    values=wall_element_parameters(p,target,grid_step=8,orientation=orientation)
    assert values==wall_element_parameters(p,target,grid_step=8,orientation=orientation)
    session=GenerationPreviewSession(s['registry']())
    g=session.generate(p,'dmd.structural_elements','1.0.0',values,grid_step=8,**s['request'](p))
    assert session.prepare_preview(g.id,p,grid_step=8),session.lifecycle.state(g.id)
    assert not session.structural_selection and len(g.result.candidates)==1
    b=ProjectSpatialGeometry().bounds(g.result.candidates[0].to_brush())
    assert b.min_z==32 and b.max_z-b.min_z==(16 if orientation=='HORIZONTAL' else 64)
    assert SpatialQueries(g.origin,ProjectSpatialGeometry()).unoccupied(g.result.candidates[0]).state is ConstraintState.SATISFIED
    assert p==before


@pytest.mark.parametrize('values',[
    {'orientation':'diagonal'},{'length':0},{'projection':-1},{'along':-1},
    {'elevation':120},{'along':500},{'section':float('nan')}])
def test_invalid_wall_request(values):
    p=support['scenario']('F01').project
    with pytest.raises(ValueError):wall_element_parameters(p,w['selection'](p),grid_step=8,**values)


def test_wall_grid_remains_enforced():
    p=support['scenario']('F01').project
    values=wall_element_parameters(p,w['selection'](p),grid_step=16)
    session=GenerationPreviewSession(s['registry']())
    g=session.generate(p,'dmd.structural_elements','1.0.0',values,grid_step=16,**s['request'](p))
    assert not session.prepare_preview(g.id,p,grid_step=16)
    assert any(d.code=='OFF_GRID' for d in g.result.diagnostics)


def test_public_wall_horizontal_vertical_accept_reload_cancel(app, tmp_path):
    out=tmp_path;out.mkdir(parents=True,exist_ok=True)
    window=MainWindow(QSettings(str(out/'settings.ini'),QSettings.Format.IniFormat));window.document.autosave_timer.stop()
    p=support['scenario']('F01').project;window.document.replace_project(p);window.grid.set_value(8)
    window.selection.set_selection((p.physical_world.objects[0].id,));window.show();before=deepcopy(p)
    from dmd.exporters.doom3_map_exporter import Doom3MapExporter
    exporter=Doom3MapExporter();path=out/'export-test.map'
    baseline=exporter.export_project(p.as_map_project(),path).read_bytes()
    try:
        window.show_structural_elements();dialog=window.structural_elements_dialog
        dialog.placement.setCurrentIndex(1);assert dialog.wall_components.count()==4
        dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        assert p==before and window.document.undo_stack.count()==0
        assert exporter.export_project(p.as_map_project(),path).read_bytes()==baseline
        QTest.qWait(100);window.workspace.views['3D'].grabFramebuffer().save(str(out/'horizontal.png'))
        dialog.wall_orientation.setCurrentIndex(1);assert not dialog.accept_button.isEnabled()
        dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        QTest.qWait(100);window.workspace.views['3D'].grabFramebuffer().save(str(out/'vertical.png'));dialog.grab().save(str(out/'dialog.png'))
        assert p==before
        dialog.accept_button.click();after=deepcopy(p)
        assert len(p.physical_world.brushes())==7 and p.physical_world.objects[0]==before.physical_world.objects[0]
        assert serialize_project(deserialize_project(serialize_project(p)))==serialize_project(p)
        assert exporter.export_project(p.as_map_project(),path).read_bytes().count(b'brushDef3')==7
        generated=next(o for o in p.physical_world.objects if o.properties.get('generation'))
        assert generated.properties['generation']['parameters']['anchor']=='WALL_X_MIN'
        window.document.undo_stack.undo();assert p==before
        window.document.undo_stack.redo();assert p==after
        window.selection.set_selection((p.physical_world.objects[0].id,))
        window.show_structural_elements();dialog=window.structural_elements_dialog;dialog.placement.setCurrentIndex(1)
        dialog.wall_fields['along'].setValue(128);dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        dialog.reject();assert p==after and window.generation.session.preview_frame is None
    finally:
        window.document.undo_stack.setClean();window.hide();window.deleteLater();app.processEvents()
