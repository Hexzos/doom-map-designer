from copy import deepcopy
from pathlib import Path
import runpy

import pytest

from dmd.core.geometry import create_box_brush
from dmd.project.model import PhysicalObject
from dmd.project.generation_interior import fit_interior_preset

fixture = runpy.run_path(str(Path(__file__).with_name('test_m17_5_box_array_regeneration.py')))


def enclosure(walls=4):
    p = fixture['project']()
    brushes = [create_box_brush(0, 0, 0, 512, 512, 8),
               create_box_brush(0, 0, 120, 512, 512, 128)]
    brushes += [create_box_brush(0, 0, 8, 8, 512, 120),
                create_box_brush(504, 0, 8, 512, 512, 120),
                create_box_brush(8, 0, 8, 504, 8, 120),
                create_box_brush(8, 504, 8, 504, 512, 120)][:walls]
    p.physical_world.objects.append(PhysicalObject('enclosure', 'Room', 'BRUSH_GROUP', tuple(brushes), 'room:r'))
    return p


@pytest.mark.parametrize('kind', ['ROOM', 'CORRIDOR', 'SOLID'])
@pytest.mark.parametrize('walls', [2, 4])
def test_actual_enclosure_fits_without_mutation(kind, walls):
    p = enclosure(walls); p.semantic_world.objects[0].kind = kind
    before = deepcopy(p)
    result = fit_interior_preset(p, 'room:r', 16)
    assert dict(result.parameters)['offset_z'] == 16
    assert dict(result.parameters)['offset_x'] == 16
    assert result.supporting_sides == walls+2
    assert p == before
    assert fit_interior_preset(p, 'room:r', 16) == result


@pytest.mark.parametrize('damage', ['floor', 'ceiling', 'wall', 'filled', 'four_random', 'small', 'invalid'])
def test_count_alone_never_certifies_an_interior(damage):
    p = enclosure(2); obj = p.physical_world.objects[0]
    brushes = list(obj.brushes)
    if damage in ['floor', 'ceiling', 'wall']:
        brushes.pop({'floor': 0, 'ceiling': 1, 'wall': 2}[damage])
    elif damage == 'filled': brushes.append(create_box_brush(8, 0, 8, 504, 512, 120))
    elif damage == 'four_random': brushes = [create_box_brush(i*32, 32, 32, i*32+16, 48, 48) for i in range(4)]
    elif damage == 'small': brushes.append(create_box_brush(8, 0, 8, 504, 512, 119))
    else: brushes[0].planes.clear()
    obj.brushes = tuple(brushes)
    with pytest.raises(ValueError): fit_interior_preset(p, 'room:r', 16)


def test_advanced_parameters_remain_user_owned(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from dmd.gui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    w = MainWindow(QSettings(str(tmp_path/'interior.ini'), QSettings.Format.IniFormat))
    w.document.autosave_timer.stop(); w.document.replace_project(enclosure()); w.selection.select('enclosure'); w.show()
    try:
        w.show_box_array(); d = w.box_array_dialog; d.preview_button.click()
        assert d.accept_button.isEnabled(), d.status.text()
        assert 'usable interior' in d.target.text()
        params = d.parameters(); d.mode.setCurrentText('Advanced')
        assert d.parameters() == params
        d.fields['offset_z'].setValue(0); d.preview_button.click()
        assert d.fields['offset_z'].value() == 0 and not d.accept_button.isEnabled()
        d.mode.setCurrentText('Preset'); d.preview_button.click()
        assert d.accept_button.isEnabled(), d.status.text()
        from PySide6.QtTest import QTest
        QTest.qWait(100)
        d.grab().save(str(tmp_path / 'dialog.png'))
        w.grab().save(str(tmp_path / 'preview.png'))
        d.accept_button.click(); assert w.document.undo_stack.count() == 1
        w.document.undo_stack.undo(); assert len(w.document.project.physical_world.objects) == 1
    finally:
        w.document.undo_stack.setClean(); w.close(); app.processEvents()
