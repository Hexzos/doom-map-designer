import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QComboBox, QDockWidget, QGroupBox, QLabel, QSplitter

from dmd.gui.main_window import MainWindow


def _app():
    return QApplication.instance() or QApplication([])


def _bottom_titles(window):
    anchor = window.docks["Inspector"]
    return {dock.windowTitle() for dock in window.tabifiedDockWidgets(anchor)}


def test_materials_is_one_native_bottom_tab_across_every_workspace(tmp_path):
    app = _app(); window = MainWindow(QSettings(str(tmp_path / "tabs.ini"), QSettings.Format.IniFormat)); window.show(); app.processEvents()
    expected = {"Materials", "Problems", "Output", "History", "Import Review"}; materials = window.docks["Materials"]; browser = window.material_browser
    assert isinstance(materials, QDockWidget) and materials.widget() is browser
    assert tuple(dock.windowTitle() for dock in window.bottom_docks) == ("Inspector", "Materials", "Problems", "Output", "History", "Import Review")
    assert _bottom_titles(window) == expected
    for workspace in ("SVG", "ASSEMBLY", "BRUSH", "3D"):
        window.workspace.set_workspace(workspace); app.processEvents()
        assert window.docks["Materials"] is materials and materials.widget() is browser and _bottom_titles(window) == expected
    window.close(); app.processEvents()


def test_materials_float_close_restore_persist_and_reset_to_native_group(tmp_path):
    app = _app(); settings = QSettings(str(tmp_path / "lifecycle.ini"), QSettings.Format.IniFormat); first = MainWindow(settings); first.show(); app.processEvents(); materials = first.docks["Materials"]
    materials.setFloating(True); app.processEvents(); assert materials.isFloating()
    materials.close(); app.processEvents(); assert materials.isHidden()
    materials.toggleViewAction().trigger(); app.processEvents(); assert materials.isVisible()
    first.close(); app.processEvents()
    second = MainWindow(settings); second.show(); app.processEvents(); assert second.docks["Materials"].isFloating()
    second.reset_editor_layout(); app.processEvents(); assert not second.docks["Materials"].isFloating() and _bottom_titles(second) == {"Materials", "Problems", "Output", "History", "Import Review"}
    second.close(); app.processEvents()


def test_final_consolidation_uses_real_collapsibles_and_material_asset_browser(tmp_path):
    app = _app(); window = MainWindow(QSettings(str(tmp_path / "ux.ini"), QSettings.Format.IniFormat)); window.show(); app.processEvents(); extrusion = window.workspace.extrusion_panel
    assert isinstance(extrusion.advanced_group, QGroupBox) and extrusion.advanced_group.isCheckable() and not extrusion.advanced_group.isChecked()
    window.workspace.set_workspace("ASSEMBLY"); app.processEvents()
    assert extrusion.preview_button.isVisible() and extrusion.generate_button.isVisible()
    assert [window.tools_panel.svg_tabs.tabText(i) for i in range(window.tools_panel.svg_tabs.count())] == ["Create", "Edit", "Semantic", "Deck"]
    assert [window.tools_panel.brush_tabs.tabText(i) for i in range(window.tools_panel.brush_tabs.count())] == ["Create", "Edit", "CSG", "Technical"]
    assert window.workspace.brush_mode.parentWidget().objectName() == "viewportControlBar"
    assert isinstance(window.material_browser.findChild(QSplitter, "materialAssetBrowser"), QSplitter)
    window.close(); app.processEvents()


def test_bottom_dock_can_be_drag_resized_to_compact_height(tmp_path):
    app = _app(); window = MainWindow(QSettings(str(tmp_path / "compact.ini"), QSettings.Format.IniFormat)); window.resize(1200, 800); window.show(); app.processEvents(); dock = window.docks["Inspector"]
    initial = dock.height(); window.resizeDocks((dock,), (64,), Qt.Orientation.Vertical); app.processEvents()
    assert dock.height() < initial and dock.height() <= 96 and window.centralWidget().height() > 600
    window.close(); app.processEvents()


def test_2_5d_primary_rows_do_not_overlap_at_narrow_tool_width(tmp_path):
    app = _app(); window = MainWindow(QSettings(str(tmp_path / "spacing.ini"), QSettings.Format.IniFormat)); window.resize(900, 620); window.show(); window.workspace.set_workspace("ASSEMBLY"); app.processEvents(); panel = window.workspace.extrusion_panel
    labels = [item for item in panel.express.findChildren(QLabel, options=Qt.FindChildOption.FindDirectChildrenOnly) if item.text() in {"Deck", "Height", "Walls", "Floor / Ceiling"}]
    controls = panel.express.findChildren(QComboBox, options=Qt.FindChildOption.FindDirectChildrenOnly)
    assert len(labels) == 4 and len(controls) == 4
    assert all(not left.geometry().intersects(right.geometry()) for index,left in enumerate(labels) for right in labels[index+1:])
    assert all(not left.geometry().intersects(right.geometry()) for index,left in enumerate(controls) for right in controls[index+1:])
    window.close(); app.processEvents()
