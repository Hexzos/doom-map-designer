from copy import deepcopy
from pathlib import Path
import runpy

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow
from dmd.persistence import serialize_project

s=runpy.run_path(str(Path(__file__).with_name('test_m18_2_floor_ceiling.py')))
app=s['app'];support=s['support']


def test_public_shaping_preview_accept_cancel(app, tmp_path):
    output=tmp_path;output.mkdir(parents=True,exist_ok=True)
    window=MainWindow(QSettings(str(output/'settings.ini'),QSettings.Format.IniFormat))
    window.document.autosave_timer.stop();p=support['scenario']('F01').project
    window.document.replace_project(p);before=deepcopy(p)
    window.selection.set_selection((p.physical_world.objects[0].id,));window.show()
    try:
        window.show_floor_ceiling();dialog=window.floor_ceiling_dialog
        assert dialog.components.count()==2
        dialog.preview_button.click();assert dialog.accept_button.isEnabled(),dialog.status.text()
        assert p==before
        frame=window.generation.session.preview_frame
        assert len(frame.wireframes)==1 and len(frame.replaced_wireframes)==1
        QTest.qWait(150)
        viewport=window.workspace.views['3D'];image=viewport.grabFramebuffer()
        assert not image.isNull()
        image.save(str(output/'floor-preview.png'));dialog.grab().save(str(output/'dialog.png'))
        assert sum(1 for x in range(0,image.width(),3) for y in range(100,image.height(),3)
                   if (lambda c:c.red()>180 and c.blue()>180 and c.green()<170)(image.pixelColor(x,y)))>10
        dialog.accept_button.click();after=deepcopy(p);assert p!=before
        window.document.undo_stack.undo();assert p==before
        window.document.undo_stack.redo();assert p==after
        window.selection.set_selection((p.physical_world.objects[0].id,))
        window.show_floor_ceiling();dialog=window.floor_ceiling_dialog
        index=next(i for i in range(dialog.components.count()) if 'CEILING' in dialog.components.itemText(i))
        dialog.components.setCurrentIndex(index);dialog.preview_button.click()
        assert dialog.accept_button.isEnabled(),dialog.status.text()
        dialog.reject();assert p==after and window.generation.session.preview_frame is None
        window.document.undo_stack.clear();window.document.undo_stack.setClean()
    finally:
        window.hide();window.deleteLater();app.processEvents()
