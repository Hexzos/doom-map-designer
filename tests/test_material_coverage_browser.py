import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from zipfile import ZipFile
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dmd.materials import MaterialRegistry
from dmd.materials.coverage import classify_coverage, CATEGORIES
from dmd.gui.docks.panels import MaterialBrowserPanel


@pytest.mark.parametrize('body,expected', [
    ('diffusemap textures/wall', 'Opaque'),
    ('bumpmap textures/local { blend diffusemap map textures/lift alphaTest .55 }', 'Perforated'),
    ('translucent diffusemap textures/glass', 'Translucent'),
    ('{ blend blend map textures/glass }', 'Translucent'),
    ('{ blend gl_one, gl_zero map textures/wall }', 'Opaque'),
    ('{ blend gl_dst_color, gl_zero map textures/wall }', 'Translucent'),
    ('{ map textures/wall }', 'Opaque'),
    ('qer_editorimage textures/wall', 'Other / Unclassified'),
    ('{ alphaTest .5 map textures/wall } forceOpaque', 'Opaque'),
    ('forceOpaque { alphaTest .5 map textures/wall }', 'Perforated'),
    ('// alphaTest .5\n diffusemap textures/wall /* translucent */', 'Opaque'),
    ('description "alphaTest translucent" diffusemap textures/wall', 'Opaque'),
    ('diffusemap textures/wall { map "_currentRender" }', 'Other / Unclassified'),
    ('{ blend custom map textures/wall }', 'Other / Unclassified'),
])
def test_effective_coverage(body, expected):
    assert classify_coverage('textures/test { '+body+' }')[0] == expected


def test_categories_respect_pk4_override_and_real_qt_selection(tmp_path):
    app = QApplication.instance() or QApplication([])
    base = tmp_path/'base'; base.mkdir()
    with ZipFile(base/'pak000.pk4', 'w') as archive:
        archive.writestr('materials/test.mtr', 'textures/test/wall { diffusemap textures/wall }')
    with ZipFile(base/'pak001.pk4', 'w') as archive:
        archive.writestr('materials/test.mtr', '''textures/test/wall { { blend diffusemap map textures/wall alphaTest .55 } }
textures/test/solid { diffusemap textures/solid }
textures/test/glass { translucent diffusemap textures/glass }
textures/test/unknown { qer_editorimage textures/unknown }''')
    registry = MaterialRegistry.from_profile({'base_path':'base'}, tmp_path)
    registry.reload()
    assert registry.resolve('textures/test/wall').coverage == 'Perforated'
    panel = MaterialBrowserPanel(); panel.registry = registry; panel.resize(800,600); panel.show(); panel.refresh(); app.processEvents()
    assert [panel.folders.topLevelItem(i).text(0) for i in range(4)] == list(CATEGORIES)
    root = panel.folders.topLevelItem(1)
    QTest.mouseClick(panel.folders.viewport(), Qt.LeftButton, pos=panel.folders.visualItemRect(root).center()); app.processEvents()
    assert root.child(0).text(0) == 'textures'
    assert panel.list.count() == 1
    item = panel.list.item(0)
    assert item.data(Qt.UserRole) == 'textures/test/wall'
    assert 'Does not seal' in item.toolTip()
    received=[];panel.material_requested.connect(received.append)
    QTest.mouseClick(panel.list.viewport(), Qt.LeftButton, pos=panel.list.visualItemRect(item).center())
    QTest.mouseClick(panel.assign_button, Qt.LeftButton)
    assert received == ['textures/test/wall']
    assert panel.tabs.tabText(1) == 'Texture Mapping'
    assert not (base/'materials').exists()
    panel.close()
