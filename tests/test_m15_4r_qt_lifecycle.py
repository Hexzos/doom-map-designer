import gc
import os
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QSettings
from PySide6.QtWidgets import QApplication
import shiboken6

from dmd.gui.main_window import MainWindow


def test_main_window_lifecycle_stress_removes_global_state_and_timers(tmp_path):
    app = QApplication.instance() or QApplication([])
    references = []
    for index in range(50):
        window = MainWindow(
            QSettings(
                str(tmp_path / f"m15_4r_lifecycle_{index}.ini"),
                QSettings.Format.IniFormat,
            )
        )
        window.show()
        app.processEvents()
        references.append(weakref.ref(window))
        window.close()
        assert not window.document.autosave_timer.isActive()
        assert all(
            not getattr(view, "navigation_timer", None)
            or not view.navigation_timer.isActive()
            for view in window.workspace.views.values()
        )
        window.deleteLater()
        del window
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    assert all(reference() is None or not shiboken6.isValid(reference()) for reference in references)
