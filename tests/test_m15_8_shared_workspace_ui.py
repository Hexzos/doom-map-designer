import os

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QComboBox

from dmd.gui.main_window import MainWindow
from dmd.gui.viewports import LabelMode


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"m15-8.ini"),QSettings.Format.IniFormat));value.show();app.processEvents();yield value;value.close();app.processEvents()


def test_workspace_switching_exposes_contextual_viewport_bars(window,app):
    for name in ("SVG","ASSEMBLY","BRUSH","3D"):
        window.workspace_actions[name].trigger();app.processEvents();assert window.workspace.current==name;container=window.workspace.stack.currentWidget();bars=container.findChildren(type(container),"viewportControlBar");assert len(bars)==1 and bars[0].isVisible()
    assert window.workspace.brush_view.parent().objectName()=="viewportControlBar"
    assert window.workspace.assembly_view.parent().objectName()=="viewportControlBar"
    assert not any(combo.objectName()=="viewportViewSelector" for combo in window.tools_panel.findChildren(QComboBox))


def test_materials_uses_shared_qdock_float_redock_and_same_model(window,app):
    dock=window.docks["Materials"];model=window.material_browser;assert dock.widget() is model and window.dockWidgetArea(dock)==Qt.DockWidgetArea.BottomDockWidgetArea
    dock.setFloating(True);app.processEvents();assert dock.isFloating() and dock.widget() is model
    dock.setFloating(False);window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,dock);app.processEvents();assert not dock.isFloating() and dock.widget() is model


def test_overlay_control_changes_authoritative_viewport_state(window,app):
    window.set_label_mode(LabelMode.ALL);app.processEvents();assert all(getattr(view,"label_mode",None) in {LabelMode.ALL,"ALL"} for view in window.workspace.views.values())
    window.set_label_mode(LabelMode.SELECTED_ONLY);assert all(getattr(view,"label_mode",None) in {LabelMode.SELECTED_ONLY,"SELECTED_ONLY"} for view in window.workspace.views.values())


def test_disabled_primary_action_explains_reason(window):
    panel=window.workspace.extrusion_panel;panel.invalidate_preview();assert not panel.generate_button.isEnabled() and "outdated" in panel.generate_button.toolTip().lower()


def test_layout_state_round_trip_preserves_materials_dock(window,app):
    dock=window.docks["Materials"];dock.setFloating(True);app.processEvents();window.preferences.save_layout(window);dock.setFloating(False);assert window.preferences.restore_layout(window);app.processEvents();assert dock.isFloating() and dock.widget() is window.material_browser
