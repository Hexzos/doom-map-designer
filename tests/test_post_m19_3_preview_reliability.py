"""Post-M19.3 placement intent and inspector regressions. All settings in tmp_path."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests.test_post_m19_3_construction import editor, launch


def begin(window, title):
    window.grid.set_value(16)
    owner = window.document.project.physical_world.objects[0]
    window.selection.set_selection((owner.id,))
    return owner, launch(window, title)


def assert_cleared(window, dialog):
    assert window.generation.session.preview_frame is None
    # The viewport creates this attribute on first presentation.
    assert getattr(window.construction.view, "_generation_preview", None) is None
    assert not dialog.accept_button.isEnabled()
    assert "ready" not in dialog.status.text().lower()
    assert not window.document.undo_stack.count()


@pytest.mark.parametrize("title", ["Pillar", "Wall element", "Platform", "Flat floor platform"])
def test_unsupported_front_click_cannot_submit_old_position(editor, title):
    w = editor
    owner, d = begin(w, title)
    w.workspace.spatial_view.setCurrentText("Front")
    d.preview()
    assert d.accept_button.isEnabled(), d.status.text()
    view = w.construction.view
    previous = w.selection.selected_ids
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=view.rect().center())
    QTest.qWait(330)
    assert_cleared(w, d)
    assert not w.construction.timer.isActive()
    assert "Perspective" in d.status.text()
    assert previous == w.selection.selected_ids
    assert owner in w.document.project.physical_world.objects
    # Orthographic views still permit explicit numeric/list-based previews.
    d.preview()
    assert d.accept_button.isEnabled(), d.status.text()
    w.construction.cancel()
    assert w.generation.session.preview_frame is None


def test_selection_repopulation_is_not_a_placement(editor):
    w = editor
    owner, d = begin(w, "Pillar")
    d.fields["y"].setValue(192)
    d.preview()
    assert d.accept_button.isEnabled()
    w.selection.clear()
    assert_cleared(w, d)
    w.selection.set_selection((owner.id,))
    assert d.wall_components.count() > 0
    QTest.qWait(340)
    assert_cleared(w, d)
    assert d.preview_button.isEnabled()
    d.fields["x"].setValue(80)
    QTest.qWait(400)
    assert d.accept_button.isEnabled(), d.status.text()
    assert "(80, 192, 0)" in d.status.text()


def test_wall_list_refresh_does_not_apply_old_wall_offsets(editor):
    w = editor
    owner, d = begin(w, "Wall element")
    ids = [bid for bid, role in zip(owner.properties["brush_ids"], owner.properties["brush_roles"])
           if role.startswith("WALL")]
    w.selection.set_selection((ids[0],))
    d.preview()
    assert d.accept_button.isEnabled(), d.status.text()
    w.selection.set_selection((ids[1],))
    assert d.wall_components.currentData() == (owner.id, ids[1])
    QTest.qWait(330)
    assert_cleared(w, d)
    d.preview()
    assert d.accept_button.isEnabled(), d.status.text()


@pytest.mark.parametrize("title", ["Pillar", "Box array"])
def test_grid_removes_ready_message(editor, title):
    w = editor
    _, d = begin(w, title)
    d.preview()
    assert d.accept_button.isEnabled(), d.status.text()
    w.grid.set_value(32)
    QTest.qWait(320)
    assert_cleared(w, d)
    assert "Preview" in d.status.text()


def test_roof_guidance_then_actual_floor_placement(editor):
    w = editor
    c = w.construction
    view = c.view
    _, d = begin(w, "Pillar")
    w.workspace.spatial_view.setCurrentText("Perspective")
    view.camera.pitch, view.camera.yaw = -70, 25
    w.frame_project()
    QTest.qWait(200)
    if not view.isValid():
        pytest.skip("Native OpenGL surface required for projection and picking")

    def click_floor(y):
        point = view._project((160, y, 0)).toPoint()
        assert view.rect().contains(point)
        QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=point)

    view.visualization = "TEXTURED"
    click_floor(160)
    assert_cleared(w, d)
    assert c.inside.text() in d.status.text()
    c.inside.click()
    QTest.qWait(200)
    click_floor(192)
    assert d.accept_button.isEnabled(), d.status.text()
    assert "(160, 192, 0)" in d.status.text()
    w.workspace.spatial_view.setCurrentText("Top")
    QTest.qWait(100)
    click_floor(160)
    assert_cleared(w, d)
    w.workspace.spatial_view.setCurrentText("Perspective")
    QTest.qWait(200)
    click_floor(160)
    assert "(160, 160, 0)" in d.status.text()
    before = len(w.document.project.physical_world.brushes())
    d.accept_button.click()
    assert w.document.undo_stack.count() == 1
    assert len(w.document.project.physical_world.brushes()) == before + 1
    w.document.undo_stack.undo()
    assert len(w.document.project.physical_world.brushes()) == before
    w.document.undo_stack.redo()
    assert len(w.document.project.physical_world.brushes()) == before + 1
