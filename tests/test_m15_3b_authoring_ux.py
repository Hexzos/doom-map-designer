import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import ExtrudeSemanticProfileCommand
from dmd.gui.snapping import GridService, SnapMode, SnapService
from dmd.project import DMDProject, PhysicalSafetyStatus, PlaneSolidService, SemanticObject


def profile(points, *, base_z=0):
    project = DMDProject.new("M15.3B")
    semantic = SemanticObject(
        "semantic:profile", "Profile", "SOLID", None,
        footprint=tuple(points), base_z=base_z, height=128, thickness=16,
        construction="SOLID", properties={"geometry_closed": True, "material": "textures/common/caulk"},
    )
    project.semantic_world.objects.append(semantic)
    return project, semantic


def assert_safe_extrusion(points, expected_brushes=1, amount=128):
    project, semantic = profile(points)
    source = tuple(semantic.footprint)
    stack = QUndoStack()
    stack.push(ExtrudeSemanticProfileCommand(project, semantic.id, amount))
    assert tuple(semantic.footprint) == source
    assert len(project.physical_world.objects) == 1
    created = project.physical_world.objects[0]
    assert len(created.brushes) == expected_brushes
    assert all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in created.brushes)
    stack.undo()
    assert not project.physical_world.objects and tuple(semantic.footprint) == source
    stack.redo()
    assert len(project.physical_world.objects) == 1


def test_grid_visibility_and_grid_snapping_are_independent_states():
    grid = GridService(16)
    snap = SnapService(grid)
    grid.set_visible(False)
    assert not grid.visible and SnapMode.GRID in snap.enabled
    assert snap.snap_point(19, 29) == (16, 32)
    snap.set_enabled(SnapMode.GRID, False)
    grid.set_visible(True)
    assert grid.visible and SnapMode.GRID not in snap.enabled


@pytest.mark.parametrize("points", [
    ((0, 0), (128, 0), (128, 64), (0, 64)),
    ((0, 0), (128, 0), (64, 96)),
    ((0, 0), (96, 0), (128, 64), (48, 112), (-16, 64)),
])
def test_convex_profiles_extrude_without_mutating_source(points):
    assert_safe_extrusion(points)


def test_concave_profile_decomposes_to_multiple_safe_brushes():
    assert_safe_extrusion(((0, 0), (128, 0), (128, 48), (48, 48), (48, 128), (0, 128)), expected_brushes=2)


def test_negative_extrusion_uses_exact_signed_z_range():
    project, semantic = profile(((0, 0), (64, 0), (64, 64), (0, 64)), base_z=32)
    command = ExtrudeSemanticProfileCommand(project, semantic.id, -96)
    command.redo()
    bounds = PlaneSolidService().analyze(command.created.brushes[0]).metrics.bounds
    assert bounds[2] == -64 and bounds[5] == 32
    assert command.created.properties["extrusion_amount"] == -96


def test_invalid_or_zero_profile_extrusion_is_rejected_without_mutation():
    project, semantic = profile(((0, 0), (64, 64), (0, 64), (64, 0)))
    with pytest.raises(ValueError, match="EXTRUDE_INVALID_PROFILE"):
        ExtrudeSemanticProfileCommand(project, semantic.id, 128)
    assert not project.physical_world.objects
    project, semantic = profile(((0, 0), (64, 0), (64, 64), (0, 64)))
    with pytest.raises(ValueError, match="EXTRUDE_HEIGHT_INVALID"):
        ExtrudeSemanticProfileCommand(project, semantic.id, 0)
    assert not project.physical_world.objects
