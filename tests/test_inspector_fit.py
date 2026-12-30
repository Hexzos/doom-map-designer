from tests.test_m20_4_e import window
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton


def test_tools(window, tmp_path):
    w = window
    t = w.tools_panel
    from PySide6.QtCore import Qt
    w.resizeDocks([w.construction.right], [250], Qt.Orientation.Horizontal)
    for key, tabs in [('SVG', t.svg_tabs), ('BRUSH', t.brush_tabs)]:
        w.workspace_actions[key].trigger()
        for i in range(tabs.count()):
            tabs.setCurrentIndex(i)
            QTest.qWait(100)
            assert t.isVisible()
            assert t.scroll.horizontalScrollBar().maximum() == 0, (key,i)
            if key == 'SVG' and i == 0:
                t.scroll.verticalScrollBar().setValue(t.scroll.verticalScrollBar().maximum())
                QTest.qWait(80)
                t.grab().save(str(tmp_path/'design.png'))
                palette = t.primitive_palette
                assert palette.horizontalScrollBar().maximum() == 0
                for name in ('drawPolylineButton', 'drawShapeButton'):
                    button = t.findChild(QPushButton, name)
                    assert button.width() >= button.sizeHint().width()
                    assert button.visibleRegion().boundingRect().width() == button.width()
