"""Selection ownership and the public Box Array workspace route."""
from copy import deepcopy
from pathlib import Path
import runpy

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from dmd.core.geometry import create_box_brush
from dmd.gui.box_array_dialog import selected_array_source
from dmd.gui.main_window import MainWindow
from dmd.project.model import PhysicalObject
from dmd.project.physical_editing import PhysicalEditingService

fixture = runpy.run_path(str(Path(__file__).with_name('test_m17_5_box_array_regeneration.py')))


def project(kind='ROOM'):
    p = fixture['project']()
    p.semantic_world.objects[0].kind = kind
    # Existing generated geometry away from the new array: ownership is real,
    # while collision checks remain enabled for every physical brush.
    p.physical_world.objects.append(PhysicalObject('physical:room', 'Room', 'BRUSH_GROUP',
        (create_box_brush(256, 256, 0, 272, 272, 16),), 'room:r'))
    return p


@pytest.mark.parametrize('kind', ['ROOM', 'CORRIDOR', 'SOLID'])
@pytest.mark.parametrize('selection', ['semantic', 'group', 'brush', 'same_owner'])
def test_generated_selection_resolves_existing_owner(kind, selection):
    p = project(kind)
    brush = PhysicalEditingService().brush_ids(p.physical_world.objects[0])[0]
    ids = {'semantic': ('room:r',), 'group': ('physical:room',),
           'brush': (brush,), 'same_owner': ('room:r', 'physical:room', brush)}[selection]
    before = deepcopy(p)
    assert selected_array_source(p, ids) is p.semantic_world.objects[0]
    assert p == before


@pytest.mark.parametrize('case', ['empty', 'manual', 'missing', 'multiple', 'wrong_type', 'mixed'])
def test_ambiguous_or_unowned_selection_is_not_inferred(case):
    p = project()
    p.physical_world.objects.append(PhysicalObject('manual', 'Room', 'BRUSH_GROUP', ()))
    ids = ('room:r',)
    if case == 'empty': ids = ()
    elif case == 'manual': ids = ('manual',)
    elif case == 'mixed': ids = ('room:r', 'manual')
    elif case == 'missing':
        p.semantic_world.objects.clear(); ids = ('physical:room',)
    elif case == 'wrong_type': p.semantic_world.objects[0].kind = 'OPENING'
    else:
        other = deepcopy(p.semantic_world.objects[0]); other.id = 'room:other'
        p.semantic_world.objects.append(other); ids = ('room:r', other.id)
    with pytest.raises(ValueError): selected_array_source(p, ids)


@pytest.mark.parametrize('workspace', ['SVG', 'ASSEMBLY', 'BRUSH', '3D'])
def test_public_dialog_routes_generated_brush_to_3d_and_tracks_selection(tmp_path, workspace):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(QSettings(str(tmp_path / 'ux.ini'), QSettings.Format.IniFormat))
    window.document.autosave_timer.stop()
    window.document.replace_project(project())
    window.show()
    try:
        window.workspace_actions[workspace].trigger()
        brush = PhysicalEditingService().brush_ids(window.document.project.physical_world.objects[0])[0]
        window.selection.select(brush)
        before = deepcopy(window.document.project)
        window.show_box_array()
        dialog = window.box_array_dialog
        assert window.ready_status.text().startswith('3D |')
        assert 'Source: Room' in dialog.target.text()
        assert dialog.preview_button.isEnabled()
        dialog.preview_button.click()
        assert dialog.accept_button.isEnabled(), dialog.status.text()
        assert window.document.project == before and window.document.undo_stack.count() == 0
        window.selection.clear()
        assert not dialog.preview_button.isEnabled() and not dialog.accept_button.isEnabled()
        assert window.generation.session.preview_frame is None
        window.selection.select('physical:room')
        assert dialog.preview_button.isEnabled()
        dialog.preview_button.click()
        QTest.qWait(100)
        if workspace == 'BRUSH':
            out = tmp_path; out.mkdir(exist_ok=True)
            window.grab().save(str(out / 'source-preview.png'))
            dialog.grab().save(str(out / 'dialog.png'))
        dialog.accept_button.click()
        assert window.document.undo_stack.count() == 1
        window.document.undo_stack.undo()
        assert window.document.project == before
    finally:
        window.document.undo_stack.setClean(); window.close(); app.processEvents()
