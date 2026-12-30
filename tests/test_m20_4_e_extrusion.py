import pytest
from PySide6.QtTest import QTest
from tests.test_m20_4_e import window


@pytest.mark.parametrize("direct", [True, False])
def test_extrusion_from_generated_plan(window, direct):
    w = window
    w.generate_layout_action.trigger()
    dialog = w.construction.active
    dialog.fields["pattern"].setCurrentText("Loop")
    dialog.preview()
    QTest.qWait(100)
    w.desktop.extrude_design.click()
    assert w.construction.active is dialog and dialog.preview_data
    if direct:
        assert dialog.extrude_button.isVisible()
        dialog.extrude_button.click()
    else:
        dialog.accept_button.click()
        assert w.desktop.extrude_design.isVisible()
        w.desktop.extrude_design.click()
    panel = w.workspace.extrusion_panel
    project = w.document.project
    assert w.workspace.current == "ASSEMBLY" and not project.physical_world.objects
    assert panel.custom_height.value() == 192
    assert panel.preview_button.isVisible() and panel.preview_button.isEnabled()
    panel.preview_button.click()
    assert panel.generate_button.isVisible() and panel.generate_button.isEnabled()
    assert not project.physical_world.objects
    panel.generate_button.click()
    assert len(project.physical_world.brushes()) == 56
    assert len(project.physical_world.openings) == 8
    w.document.undo_stack.undo()
    assert not project.physical_world.objects and len(project.semantic_world.objects)==8
