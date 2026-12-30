"""Focused generation/regeneration acceptance, with no routine MAP checkpoints."""

from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
import json
import os
import subprocess
import sys

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QUndoCommand
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from dmd.core.deck import Deck
from dmd.core.generative.contracts import SemanticScope, ValidationState
from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.geometry import create_box_brush
from dmd.gui.documents.controller import DocumentController
from dmd.gui.generative_controller import GenerationController
from dmd.gui.selection import SelectionService
from dmd.gui.snapping.service import GridService
from dmd.persistence import serialize_project, DmdProjectStore
from dmd.project.box_array import BoxArray, preset_parameters
from dmd.project.generative_context import capture_context
from dmd.project.generation_regeneration import regeneration_set
from dmd.project.model import DMDProject, SemanticObject, PhysicalObject
from dmd.project.physical_editing import PhysicalEditingService, PlaneSolidService


def project():
    p = DMDProject.new("Array", project_id="project:array")
    p.add_deck(Deck("deck:d", "Deck", 0, 0))
    p.semantic_world.objects.append(SemanticObject("room:r", "Room", "ROOM", "deck:d",
        footprint=((0, 0), (512, 0), (512, 512), (0, 512)), height=128, thickness=8,
        construction="HOLLOW", properties={"geometry_closed": True}))
    return p


def registry():
    r = GeneratorRegistry()
    r.register(BoxArray())
    return r


def context(p):
    return capture_context(p, scope=SemanticScope.SELECTED, deck_id="deck:d", grid_step=16, source_ids=("room:r",))


def execute(p, values=None, seed=0):
    return registry().execute("dmd.box_array", "1.0.0", context(p), values or {}, seed=seed)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def env(app):
    document = DocumentController(SimpleNamespace(autosave_interval=lambda: 3600))
    document.autosave_timer.stop()
    document.replace_project(project())
    controller = GenerationController(document, registry(), GridService(16), SelectionService())
    yield document, controller
    document.undo_stack.clear()
    document.deleteLater()
    app.processEvents()


def generate(controller, values=None):
    return controller.generate("dmd.box_array", "1.0.0", values or {}, scope=SemanticScope.SELECTED,
        deck_id="deck:d", source_ids=("room:r",), seed=0)


def install(controller):
    proposal = generate(controller)
    return controller.accept(proposal.id)


def test_deterministic_normalization_order_and_roles():
    p = project()
    a = execute(p, {"width": 16, "rows": 2})
    b = execute(p, {"rows": 2, "width": 16.0})
    assert a.valid and a == b and len(a.candidates) == 4
    assert len({c.id for c in a.candidates}) == 4
    bounds = [PlaneSolidService().analyze(c.to_brush()).metrics.bounds for c in a.candidates]
    assert [b[:2] for b in bounds] == [(0, 0), (32, 0), (0, 32), (32, 32)]
    assert a.parameters.read()["role"] == "SOLID"


def test_seeds_reproduce_and_only_jitter_changes_geometry():
    p = project()
    values = {"offset_x": 64., "offset_y": 64., "spacing_x": 64., "spacing_y": 64., "jitter_steps": 1}
    a, b = execute(p, values, 1), execute(p, values, 2)
    assert a.valid and b.valid and a == execute(p, values, 1)
    assert [c.planes for c in a.candidates] != [c.planes for c in b.candidates]
    assert [c.planes for c in execute(p, seed=1).candidates] == [c.planes for c in execute(p, seed=2).candidates]


def test_deterministic_between_processes():
    script = '''import runpy,json
m=runpy.run_path("tests/test_m17_5_box_array_regeneration.py")
r=m["execute"](m["project"]())
print(json.dumps(m["asdict"](r),sort_keys=True))'''
    outputs = [subprocess.check_output([sys.executable, "-c", script], env=dict(os.environ, PYTHONHASHSEED=seed)) for seed in ("7", "99")]
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize("values", [{"rows": True}, {"width": "16"}, {"width": float("nan")}, {"orientation": 45}, {"rows": 16, "columns": 16}, {"width": 17}, {"minimum_clearance": 32}, {"offset_x": 512}])
def test_invalid_parameters_or_spatial_constraints_rejected(values):
    result = execute(project(), values)
    assert not result.valid and not result.candidates


def test_rotated_box_and_external_collision():
    p = project()
    result = execute(p, {"width": 32., "orientation": 90})
    assert result.valid
    assert PlaneSolidService().analyze(result.candidates[0].to_brush()).metrics.bounds == (0, 0, 0, 16, 32, 16)
    p.physical_world.objects.append(PhysicalObject("external", "External", "BRUSH_GROUP", (create_box_brush(0, 0, 0, 16, 16, 16),)))
    assert not execute(p).valid


def test_regeneration_preview_cancel_then_atomic_accept_and_exact_undo(env, monkeypatch):
    document, controller = env
    original = install(controller)
    before = serialize_project(document.project)
    proposal = controller.regenerate_selected(original.physical_ids, {"rows": 1, "columns": 3})
    assert controller.preview(proposal.id)
    assert serialize_project(document.project) == before
    controller.cancel(proposal.id)
    assert serialize_project(document.project) == before
    proposal = controller.regenerate_selected(original.physical_ids, {"rows": 1, "columns": 3})
    result = controller.accept(proposal.id)
    assert result.replaced_ids == tuple(sorted(original.physical_ids))
    assert document.undo_stack.count() == 2 and result.brush_count == 3
    assert not set(result.physical_ids).intersection(original.physical_ids)
    after = serialize_project(document.project)
    monkeypatch.setattr(controller.session.registry, "execute", lambda *a, **k: pytest.fail("Redo regenerated"))
    document.undo_stack.undo()
    assert serialize_project(document.project) == before
    document.undo_stack.redo()
    assert serialize_project(document.project) == after


@pytest.mark.parametrize("change", ["component", "group", "geometry", "material", "metadata", "locked", "receipt"])
def test_manual_conflicts_never_overwritten(env, change):
    document, controller = env
    result = install(controller)
    obj = document.project.physical_world.objects[0]
    editing = PhysicalEditingService()
    if change == "component": obj.properties = editing.mark_modified(obj, "MOVE")
    elif change == "group": obj.properties = editing.mark_group_transformed(obj, "MOVE")
    elif change == "geometry": obj.brushes = (create_box_brush(64, 64, 0, 80, 80, 16),)
    elif change == "material": obj.brushes[0].material = "textures/common/nodraw"
    elif change == "metadata": obj.properties["generation"]["seed"] = 12
    elif change == "locked": obj.properties["physical_locked"] = True
    else: obj.properties["generation"].pop("set_physical_ids")
    before = serialize_project(document.project)
    with pytest.raises(ValueError, match="REGENERATION"):
        controller.regenerate_selected(result.physical_ids)
    assert serialize_project(document.project) == before and document.undo_stack.count() == 1


@pytest.mark.parametrize("change", ["source", "external", "original", "opening", "relationship"])
def test_changes_after_preview_rejected_preserving_redo(env, change):
    document, controller = env
    result = install(controller)
    proposal = controller.regenerate_selected(result.physical_ids, {"rows": 1})
    controller.preview(proposal.id)
    document.undo_stack.push(QUndoCommand("sentinel"))
    document.undo_stack.undo()
    p = document.project
    if change == "source": p.semantic_world.objects[0].height += 16
    elif change == "external": p.physical_world.objects.append(PhysicalObject("external", "External", "BRUSH_GROUP", (create_box_brush(256, 256, 0, 272, 272, 16),)))
    elif change == "original": p.physical_world.objects[0].properties = PhysicalEditingService().mark_modified(p.physical_world.objects[0], "MOVE")
    elif change == "opening": p.physical_world.openings.append({"id": "opening:new", "bounds": [0, 0, 0, 16, 16, 16]})
    else: p.semantic_world.relationships.append({"source_id": "room:r", "target_id": "room:r", "kind": "CUSTOM"})
    before = serialize_project(p)
    with pytest.raises((ValueError, RuntimeError)):
        controller.accept(proposal.id)
    assert serialize_project(p) == before and document.undo_stack.canRedo()
    assert document.undo_stack.index() == 1


def test_failed_replacement_preserves_original_and_redo(env, monkeypatch):
    document, controller = env
    result = install(controller)
    proposal = controller.regenerate_selected(result.physical_ids, {"rows": 1})
    document.undo_stack.push(QUndoCommand("sentinel")); document.undo_stack.undo()
    before = serialize_project(document.project)
    def fail(*_): raise ValueError("injected transaction failure")
    monkeypatch.setattr("dmd.project.physical_commit.validate_project", fail)
    with pytest.raises(ValueError, match="injected"):
        controller.accept(proposal.id)
    assert serialize_project(document.project) == before and document.undo_stack.canRedo()


def test_save_reload_can_regenerate_and_missing_source_blocks(env, tmp_path):
    document, controller = env
    installed = install(controller)
    store = DmdProjectStore()
    saved = store.save(document.project, tmp_path / "array.dmd")
    restored = store.open(saved)
    assert regeneration_set(restored, installed.physical_ids)[0] == installed.physical_ids
    document.replace_project(restored)
    proposal = controller.regenerate_selected(installed.physical_ids, {"rows": 1})
    assert controller.preview(proposal.id)
    controller.cancel(proposal.id)
    restored.semantic_world.objects.clear()
    with pytest.raises(ValueError, match="SOURCE_UNAVAILABLE"):
        controller.regenerate_selected(installed.physical_ids)


def test_public_preset_advanced_equivalence_and_runtime(app, tmp_path):
    from dmd.gui.main_window import MainWindow
    window = MainWindow(QSettings(str(tmp_path / "array.ini"), QSettings.Format.IniFormat))
    window.document.autosave_timer.stop()
    window.document.replace_project(project())
    window.selection.set_selection(("room:r",))
    window.show()
    try:
        window.show_box_array()
        dialog = window.box_array_dialog
        preset = BoxArray().validate_parameters(dialog.parameters()).parameters
        dialog.mode.setCurrentText("Advanced")
        assert BoxArray().validate_parameters(dialog.parameters()).parameters == preset
        dialog.preview_button.click()
        assert dialog.accept_button.isEnabled(), dialog.status.text()
        assert window.ready_status.text().startswith("3D |")
        assert not window.document.project.physical_world.objects
        QTest.qWait(100)
        viewport = window.workspace.views["3D"]
        image = viewport.grabFramebuffer()
        # Inspect the viewport body, excluding the magenta Preview label.
        assert sum(1 for x in range(0, image.width(), 2) for y in range(120, image.height(), 2)
                   if (lambda c: c.red() > 180 and c.blue() > 180 and c.green() < 170)(image.pixelColor(x, y))) > 20
        output = tmp_path; output.mkdir(exist_ok=True)
        window.grab().save(str(output / "array-preview.png"))
        dialog.grab().save(str(output / "array-advanced.png"))
        dialog.accept_button.click()
        assert len(window.document.project.physical_world.objects) == 1
        window.show_box_array(True)
        dialog = window.box_array_dialog
        dialog.fields["rows"].setValue(1)
        dialog.preview_button.click()
        assert dialog.accept_button.isEnabled(), dialog.status.text()
        dialog.accept_button.click()
        assert window.document.undo_stack.count() == 2
        assert len(window.document.project.physical_world.objects[0].brushes) == 2
    finally:
        window.document.undo_stack.setClean()
        window.close()
        app.processEvents()


def test_regeneration_preserves_other_set_with_same_semantic_owner(env):
    document, controller = env
    first = install(controller)
    other = generate(controller, {"offset_x": 256.})
    second = controller.accept(other.id)
    original_other = deepcopy(document.project.physical_world.objects[1])
    proposal = controller.regenerate_selected(first.physical_ids, {"rows": 1})
    result = controller.accept(proposal.id)
    assert second.physical_ids[0] in result.preserved_ids
    assert not set(result.replaced_ids).intersection(result.preserved_ids)
    assert next(o for o in document.project.physical_world.objects if o.id == original_other.id) == original_other
    assert set(document.project.semantic_world.objects[0].generated_object_ids) == set(second.physical_ids + result.physical_ids)


def test_candidate_collisions_from_seed_are_rejected():
    result = execute(project(), {"rows": 1, "columns": 8, "offset_x": 64., "offset_y": 64.,
                                "spacing_x": 0., "jitter_steps": 1}, seed=0)
    assert not result.valid and any(d.code == "CANDIDATE_COLLISION" for d in result.diagnostics)


def test_regeneration_external_collision_keeps_original(env):
    document, controller = env
    first = install(controller)
    external = PhysicalObject("external", "External", "BRUSH_GROUP", (create_box_brush(128, 0, 0, 144, 16, 16),))
    document.project.physical_world.objects.append(external)
    before = serialize_project(document.project)
    proposal = controller.regenerate_selected(first.physical_ids, {"offset_x": 128.})
    assert controller.preview(proposal.id) is None
    with pytest.raises(ValueError): controller.accept(proposal.id)
    assert serialize_project(document.project) == before


def test_metadata_conflict_removes_preview_on_content_event(env):
    document, controller = env
    first = install(controller)
    proposal = controller.regenerate_selected(first.physical_ids, {"rows": 1})
    assert controller.preview(proposal.id)
    document.project.physical_world.objects[0].properties["physical_locked"] = True
    document.notify_content_changed()
    assert controller.session.preview_frame is None
