from copy import deepcopy
from pathlib import Path
import runpy

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow

s=runpy.run_path(str(Path(__file__).with_name('test_m18_3_wall_shaping.py')))
app=s['app'];support=s['support']


def test_public_wall_projection_and_selection_invalidation(app, tmp_path):
    output = tmp_path
    window=MainWindow(QSettings(str(output/'settings.ini'),QSettings.Format.IniFormat))
    window.document.autosave_timer.stop();p=support['scenario']('F01').project
    window.document.replace_project(p);window.grid.set_value(8)
    window.selection.set_selection((p.physical_world.objects[0].id,));window.show();before=deepcopy(p)
    try:
        window.show_wall_shaping();dialog=window.floor_ceiling_dialog
        assert dialog.windowTitle()=='Wall Shaping' and dialog.components.count()==4
        viewport=window.workspace.views['3D'];objects=tuple(viewport._objects())
        assert dialog.components.currentIndex()==-1
        dialog.components.setCurrentIndex(0)
        assert dialog.accept_button.isEnabled(),dialog.status.text()
        assert p==before and tuple(viewport._objects())==objects
        frame=window.generation.session.preview_frame
        assert len(frame.wireframes)==len(frame.replaced_wireframes)==1
        QTest.qWait(150);image=viewport.grabFramebuffer();assert not image.isNull()
        image.save(str(output/'wall-preview.png'));dialog.grab().save(str(output/'dialog.png'))
        assert sum(1 for x in range(0,image.width(),3) for y in range(100,image.height(),3)
            if (lambda c:c.red()>180 and c.blue()>180 and c.green()<170)(image.pixelColor(x,y)))>10
        window.selection.set_selection(())
        assert not dialog.accept_button.isEnabled() and window.generation.session.preview_frame is None
        dialog.components.setCurrentIndex(0)
        dialog.preview_button.click();assert dialog.accept_button.isEnabled()
        dialog.accept_button.click();after=deepcopy(p);assert p!=before and window.document.undo_stack.count()==1
        window.document.undo_stack.undo();assert p==before
        window.document.undo_stack.redo();assert p==after
        window.show_floor_ceiling();floor=window.floor_ceiling_dialog
        assert floor.windowTitle()=='Floor & Ceiling Shaping'
        floor.reject();window.document.undo_stack.clear();window.document.undo_stack.setClean()
        original_selection=tuple(window.selection.selected_ids)
        window.show_wall_shaping();wall=window.floor_ceiling_dialog
        wall.components.setCurrentIndex(0)
        wall.fields['offset_horizontal'].setValue(256)
        wall.preview_button.click();assert wall.accept_button.isEnabled(),wall.status.text()
        wall.reject();assert tuple(window.selection.selected_ids)==original_selection
        assert p==after and window.document.undo_stack.count()==0
    finally:window.hide();window.deleteLater();app.processEvents()
