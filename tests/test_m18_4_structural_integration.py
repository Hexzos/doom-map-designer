from copy import deepcopy
from pathlib import Path
import runpy
import re
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.persistence import serialize_project,deserialize_project

s=runpy.run_path(str(Path(__file__).with_name('test_m18_4_structural_elements.py')))
app=s['app'];support=s['support']


def test_public_structural_workflow_export_and_atomicity(app, tmp_path):
    out=tmp_path;out.mkdir(parents=True,exist_ok=True)
    window=MainWindow(QSettings(str(out/'settings.ini'),QSettings.Format.IniFormat))
    window.document.autosave_timer.stop();p=support['scenario']('F01').project
    window.document.replace_project(p);window.grid.set_value(16)
    window.selection.set_selection((p.physical_world.objects[0].id,));window.show()
    before=deepcopy(p);selected=tuple(window.selection.selected_ids)
    exporter=Doom3MapExporter();path=out/'preview-exclusion.map'
    baseline=exporter.export_project(p.as_map_project(),path).read_bytes()
    try:
        window.show_structural_elements();dialog=window.structural_elements_dialog
        dialog.fields['element'].setCurrentIndex(2);dialog.fields['width'].setValue(128);dialog.fields['height'].setValue(96)
        view=window.workspace.views['3D'];objects=tuple(view._objects())
        dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        assert len(window.generation.session.preview_frame.wireframes)==3
        assert p==before and tuple(view._objects())==objects and window.document.undo_stack.count()==0
        assert exporter.export_project(p.as_map_project(),path).read_bytes()==baseline
        assert serialize_project(deserialize_project(serialize_project(p)))==serialize_project(before)
        QTest.qWait(150);image=view.grabFramebuffer();assert not image.isNull()
        image.save(str(out/'frame-preview.png'));dialog.grab().save(str(out/'dialog.png'))
        assert sum(1 for x in range(0,image.width(),3) for y in range(100,image.height(),3)
            if (lambda c:c.red()>180 and c.blue()>180 and c.green()<170)(image.pixelColor(x,y)))>10
        dialog.fields['x'].setValue(80);assert not dialog.accept_button.isEnabled() and window.generation.session.preview_frame is None
        dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        dialog.reject();assert p==before and tuple(window.selection.selected_ids)==selected
        window.show_structural_elements();dialog=window.structural_elements_dialog
        dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        dialog.accept_button.click();after=deepcopy(p)
        assert len(p.physical_world.brushes())==7 and window.document.undo_stack.count()==1
        window.document.undo_stack.undo();assert p==before
        window.document.undo_stack.redo();assert p==after
        data=exporter.export_project(p.as_map_project(),path).read_bytes()
        (out/'accepted-before-reload.map').write_bytes(data)
        assert data.count(b'brushDef3')==7
        restored=deserialize_project(serialize_project(p))
        reloaded=exporter.export_project(restored.as_map_project(),path).read_bytes()
        (out/'accepted-after-reload.map').write_bytes(reloaded)
        # Persistence canonically sorts PhysicalObjects by ID; export retains
        # that order. Compare complete face records, not primitive ordinals.
        blocks=lambda blob:sorted(re.findall(rb'brushDef3\s*\{([^}]+)\}',blob))
        assert blocks(reloaded)==blocks(data)
        window.show_structural_elements();dialog=window.structural_elements_dialog
        window.grid.set_value(8);assert not dialog.accept_button.isEnabled()
        window.show_wall_shaping();assert not dialog.isVisible() and window.generation.session.preview_frame is None
        window.floor_ceiling_dialog.reject()
        window.show_structural_elements();elements=window.structural_elements_dialog
        window.show_box_array();assert not elements.isVisible()
        window.box_array_dialog.reject()
    finally:
        window.document.undo_stack.setClean();window.hide();window.deleteLater();app.processEvents()
