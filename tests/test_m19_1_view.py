from pathlib import Path
import runpy
from PySide6.QtCore import Qt, QSettings
from PySide6.QtTest import QTest
from dmd.gui.main_window import MainWindow

s=runpy.run_path(str(Path(__file__).with_name('test_m19_1_local.py')))
app=s['app']


def test_wall_pick(app,tmp_path):
    p=s['s']['support']['scenario']('F03').project
    w=MainWindow(QSettings(str(tmp_path/'view.ini'),QSettings.Format.IniFormat))
    w.document.autosave_timer.stop()
    w.document.replace_project(p)
    w.grid.set_value(8)
    w.show()
    try:
        w.selection.set_selection(())
        w.show_wall_shaping()
        d=w.floor_ceiling_dialog
        v=w.workspace.views['3D']
        v.frame_project()
        QTest.qWait(300)
        assert not d.accept_button.isEnabled()
        for row in v._geometry_hits:
            point=row[1].boundingRect().center().toPoint()
            hit=v._exact_hit(point)
            if hit and hit[3] and (hit[2],hit[3].brush_id) in d.context.entries:
                QTest.mouseClick(v,Qt.MouseButton.LeftButton,pos=point)
                assert d.components.currentData()==(hit[2],hit[3].brush_id)
                break
        else:raise AssertionError('No projected wall')
        key=s['s']['selection'](p,owner='semantic:room-a')
        w.selection.set_selection((key[1],))
        assert d.accept_button.isEnabled(),d.status.text()
        d.fields['width'].setValue(8000)
        assert w.generation.session.preview_frame is None
        QTest.qWait(400)
        assert not d.accept_button.isEnabled()
        w.grid.set_value(16)
        assert not d.accept_button.isEnabled()
        d.fields['width'].setValue(32)
        w.show_modular()
        QTest.qWait(300)
        assert not w.document.undo_stack.count()
        assert w.generation.session.preview_frame is None
    finally:
        w.hide()
        w.deleteLater()
        app.processEvents()
