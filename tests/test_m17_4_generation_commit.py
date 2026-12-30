"""Accept via the actual document/QUndoStack, transaction and viewport paths."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QUndoCommand
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.core.generative.contracts import ValidationState, SemanticScope
from dmd.core.generative.proposals import ProposalState, ProposalRequirements
from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.commands.physical_commands import GeneratePhysicalGeometryCommand
from dmd.gui.documents.controller import DocumentController
from dmd.gui.generative_controller import GenerationController
from dmd.gui.selection import SelectionService
from dmd.gui.snapping.service import GridService
from dmd.gui.viewports.opengl import OpenGLViewport
from dmd.persistence import serialize_project, DmdProjectStore
from dmd.project.model import PhysicalObject, SourceRecord, SourceType
from dmd.project.physical_commit import PhysicalCommitService
from dmd.core.deck import Deck
from dmd.core.generative.registry import GeneratorRegistry
from dmd.project._generative_probe import InternalBoxProbe
from dmd.project.model import DMDProject, SemanticObject


def project():
    p = DMDProject.new("Proposal", project_id="project:proposal")
    p.add_deck(Deck("deck:d", "Deck", 0, 0))
    p.semantic_world.objects.append(SemanticObject(
        "room:r", "Room", "ROOM", "deck:d", footprint=((0, 0), (128, 0), (128, 128), (0, 128)),
        height=128, thickness=8, construction="HOLLOW", properties={"geometry_closed": True}))
    return p


def registry():
    value = GeneratorRegistry()
    value.register(InternalBoxProbe())
    return value


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def env(app):
    document = DocumentController(SimpleNamespace(autosave_interval=lambda: 3600))
    document.autosave_timer.stop()
    p = project()
    p.sources.append(SourceRecord("source:r", SourceType.SVG, "fixture.svg"))
    p.semantic_world.objects[0].source_id = "source:r"
    p.semantic_world.objects[0].source_object_id = "svg:room"
    document.replace_project(p)
    selection, grid = SelectionService(), GridService(16)
    controller = GenerationController(document, registry(), grid, selection)
    yield document, controller, selection, grid
    document.undo_stack.clear()
    document.deleteLater()
    app.processEvents()


def generate(controller, values=None, **kwargs):
    return controller.generate("dmd.internal.box_probe", "1.1.0", values or {},
                               scope=SemanticScope.SELECTED, deck_id="deck:d", source_ids=("room:r",), seed=17, **kwargs)


def test_accept_appends_one_transaction_and_consumes_preview(env):
    document, controller, selection, grid = env
    p = document.project
    existing = PhysicalObject("physical:existing", "Existing", "BRUSH_GROUP",
                              (create_box_brush(256, 256, 0, 272, 272, 16),), "room:r", properties={"custom": "preserve"})
    p.physical_world.objects.append(existing)
    p.semantic_world.objects[0].generated_object_ids.append(existing.id)
    p.physical_world.extensions["custom"] = {"preserve": [1]}
    properties = deepcopy(p.semantic_world.objects[0].properties)
    proposal = generate(controller)
    assert controller.preview(proposal.id)
    result = controller.accept(proposal.id)
    assert document.undo_stack.count() == 1 and document.undo_stack.index() == 1
    assert result.brush_count == 1 and len(p.physical_world.objects) == 2
    assert p.physical_world.objects[0] == existing
    assert p.semantic_world.objects[0].properties == properties
    assert p.semantic_world.objects[0].generated_object_ids == [existing.id, *result.physical_ids]
    assert p.physical_world.extensions["custom"] == {"preserve": [1]}
    assert selection.selected_ids == result.physical_ids
    assert controller.session.preview_frame is None
    assert controller.session.lifecycle.state(proposal.id).state is ProposalState.DISCARDED
    with pytest.raises(ValueError, match="DISCARDED"):
        controller.accept(proposal.id)
    assert document.undo_stack.count() == 1


def test_undo_redo_restores_exact_identity_metadata_and_never_regenerates(env, monkeypatch):
    document, controller, selection, _ = env
    p = document.project
    before = serialize_project(p)
    proposal = generate(controller)
    controller.accept(proposal.id)
    after = serialize_project(p)
    monkeypatch.setattr(controller.session.registry, "execute", lambda *a, **k: pytest.fail("Redo regenerated"))
    document.undo_stack.undo()
    assert serialize_project(p) == before and not selection.selected_ids
    document.undo_stack.redo()
    assert serialize_project(p) == after
    document.undo_stack.undo()
    document.undo_stack.redo()
    assert serialize_project(p) == after


def test_provenance_uses_existing_taxonomy_and_preserves_origins(env):
    document, controller, _, _ = env
    proposal = generate(controller)
    result = controller.accept(proposal.id)
    obj = document.project.physical_world.objects[0]
    data = obj.properties["generation"]
    assert obj.properties["provenance"] == "GENERATED_PHYSICAL"
    assert obj.semantic_object_id == "room:r"
    assert data["generator_id"] == "dmd.internal.box_probe" and data["generator_version"] == "1.1.0"
    assert data["seed"] == 17 and data["parameters"] == proposal.result.parameters.read()
    assert data["context_revision"] == proposal.origin.relevant_revision
    assert data["sources"][0]["source_object_id"] == "svg:room"
    assert data["sources"][0]["source_id"] == "source:r"
    assert data["physical_id"] == result.physical_ids[0]
    assert data["candidates"][0]["brush_id"] == obj.properties["brush_ids"][0]
    assert data["candidates"][0]["candidate_id"] == proposal.result.candidates[0].id


@pytest.mark.parametrize("change", ["geometry", "opening", "relation", "grid"])
def test_stale_accept_is_rejected_at_edit_boundary(env, monkeypatch, change):
    document, controller, _, grid = env
    proposal = generate(controller)
    controller.preview(proposal.id)
    assert controller.session.lifecycle.state(proposal.id).ready_for_accept
    original = document.push_prepared

    def queued_edit_then_execute(factory):
        # Simulate another edit arriving before the queued Accept executes.
        if change == "geometry":
            document.project.semantic_world.objects[0].height += 16
        elif change == "opening":
            document.project.physical_world.openings.append({"id": "opening:new", "bounds": [64, 64, 0, 80, 80, 96]})
        elif change == "relation":
            document.project.semantic_world.relationships.append({"id": "relation:new"})
        else:
            grid.set_value(8)
        return original(factory)

    monkeypatch.setattr(document, "push_prepared", queued_edit_then_execute)
    with pytest.raises(ValueError, match="STALE"):
        controller.accept(proposal.id)
    assert not document.project.physical_world.objects and document.undo_stack.count() == 0
    assert controller.session.preview_frame is None


def test_discarded_proposal_preserves_existing_redo_branch(env):
    document, controller, _, _ = env
    document.push(QUndoCommand("Existing"))
    document.undo_stack.undo()
    proposal = generate(controller)
    controller.cancel(proposal.id)
    before = serialize_project(document.project)
    with pytest.raises(ValueError, match="DISCARDED"):
        controller.accept(proposal.id)
    assert serialize_project(document.project) == before
    assert document.undo_stack.count() == 1 and document.undo_stack.index() == 0 and document.undo_stack.canRedo()


@pytest.mark.parametrize("failure", ["validation", "prepared_snapshot"])
def test_transaction_failure_never_leaves_partial_geometry_or_history(env, monkeypatch, failure):
    document, controller, _, _ = env
    proposal = generate(controller)
    before = serialize_project(document.project)
    document.push(QUndoCommand("Existing"))
    document.undo_stack.undo()
    def fail(*args, **kwargs):
        raise RuntimeError("injected application failure")
    if failure == "validation":
        monkeypatch.setattr("dmd.project.physical_commit.validate_project", fail)
    else:
        monkeypatch.setattr(GeneratePhysicalGeometryCommand, "from_prepared", fail)
    with pytest.raises(RuntimeError, match="injected"):
        controller.accept(proposal.id)
    assert serialize_project(document.project) == before
    assert document.undo_stack.count() == 1 and document.undo_stack.index() == 0
    assert document.undo_stack.canRedo()
    assert controller.session.lifecycle.active.id == proposal.id


@pytest.mark.parametrize("kind", ["invalid", "insufficient", "empty"])
def test_invalid_incomplete_and_empty_results_cannot_accept(env, kind):
    document, controller, _, _ = env
    original = generate(controller)
    if kind == "insufficient":
        proposal = controller.session.lifecycle.create(original.result, original.origin, ProposalRequirements(require_reservations=True))
    else:
        result = replace(original.result, validation=ValidationState.INVALID) if kind == "invalid" else replace(original.result, candidates=())
        proposal = controller.session.lifecycle.create(result, original.origin)
    with pytest.raises(ValueError, match="GENERATION_ACCEPT"):
        controller.accept(proposal.id)
    assert not document.project.physical_world.objects and document.undo_stack.count() == 0


def test_worker_thread_cannot_accept_or_mutate(env):
    document, controller, _, _ = env
    proposal = generate(controller)
    errors = []
    def worker():
        try: controller.accept(proposal.id)
        except RuntimeError as exc: errors.append(str(exc))
    thread = Thread(target=worker)
    thread.start(); thread.join()
    assert errors == ["DOCUMENT_EDIT_REQUIRES_OWNER_THREAD"]
    assert document.undo_stack.count() == 0 and not document.project.physical_world.objects


def test_reentrant_document_push_is_rejected(env):
    document, _, _, _ = env
    with pytest.raises(RuntimeError, match="REENTRANT"):
        document.push_prepared(lambda p: document.push(QUndoCommand("nested")))
    assert document.undo_stack.count() == 0


def test_save_reload_and_map_include_only_accepted_geometry(env, tmp_path):
    document, controller, _, _ = env
    p = document.project
    proposal = generate(controller)
    controller.preview(proposal.id)
    store, exporter = DmdProjectStore(), Doom3MapExporter()
    before = store.save(p, tmp_path / "before.dmd")
    before_map = exporter.export_project(p.as_map_project(), tmp_path / "before.map", include_player_start=False, include_light=False)
    assert not store.open(before).physical_world.objects
    assert "brushDef3" not in before_map.read_text()
    controller.accept(proposal.id)
    accepted = serialize_project(p)
    after = store.save(p, tmp_path / "after.dmd")
    restored = store.open(after)
    assert serialize_project(restored) == accepted
    after_map = exporter.export_project(restored.as_map_project(), tmp_path / "after.map", include_player_start=False, include_light=False)
    assert after_map.read_text().count("brushDef3") == 1
    assert restored.physical_world.objects[0].properties["generation"]["proposal_id"] == proposal.id


def test_real_viewport_preview_is_distinct_unpickable_and_removed(env, app, tmp_path):
    document, controller, selection, grid = env
    views = [OpenGLViewport(selection, grid=grid), OpenGLViewport(selection, grid=grid)]
    controller.views = tuple(views)
    root = tmp_path
    root.mkdir(parents=True, exist_ok=True)
    try:
        for view, mode in zip(views, ("Top", "Perspective")):
            view.resize(640, 480); view.set_project(document.project); view.set_view(mode)
            if mode == "Perspective": view._frame_perspective((0, 0, 0, 128, 128, 128))
            view.show()
        proposal = generate(controller)
        controller.preview(proposal.id)
        QTest.qWait(150)
        for index, view in enumerate(views):
            screenshot = view.grabFramebuffer()
            assert view.isValid() and not screenshot.isNull()
            assert screenshot.save(str(root / f"preview-{index}.png"))
            magenta = sum(1 for y in range(screenshot.height()) for x in range(screenshot.width())
                          if (c := screenshot.pixelColor(x, y)).red() > 180 and c.blue() > 180 and c.green() < 170)
            assert magenta > 10
            assert not view._geometry_hits and not view._screen_items and not view._objects()
        QTest.mouseClick(views[0], Qt.MouseButton.LeftButton, pos=views[0]._project((16, 16, 0)).toPoint())
        assert not selection.selected_ids
        controller.cancel(proposal.id)
        assert all(view._generation_preview is None for view in views)
        replacement = generate(controller, {"size_steps": 2})
        controller.preview(replacement.id)
        document.project.semantic_world.objects[0].height += 16
        document.notify_content_changed()
        assert all(view._generation_preview is None for view in views)
        accepted = generate(controller)
        controller.preview(accepted.id)
        controller.accept(accepted.id)
        QTest.qWait(80)
        assert all(view._generation_preview is None and view._objects() for view in views)
        assert views[0].grabFramebuffer().save(str(root / "accepted.png"))
        document.undo_stack.undo()
        assert not views[0]._objects()
    finally:
        controller.views = ()
        for view in views: view.close(); view.deleteLater()
        app.processEvents()


def test_no_change_does_not_enter_history(env, monkeypatch):
    document, controller, _, _ = env
    proposal = generate(controller)
    before = serialize_project(document.project)
    monkeypatch.setattr(PhysicalCommitService, "commit", lambda *_: SimpleNamespace(brush_count=0))
    with pytest.raises(ValueError, match="NO_CHANGE"):
        controller.accept(proposal.id)
    assert serialize_project(document.project) == before
    assert document.undo_stack.count() == 0


def test_failed_fresh_capture_removes_preview_without_mutation(env, monkeypatch):
    document, controller, _, _ = env
    proposal = generate(controller)
    controller.preview(proposal.id)
    before = serialize_project(document.project)
    def fail(*args):
        raise ValueError("capture unavailable")
    monkeypatch.setattr(controller.session, "_current", fail)
    with pytest.raises(ValueError, match="capture unavailable"):
        controller.accept(proposal.id)
    assert controller.session.preview_frame is None
    assert serialize_project(document.project) == before
    assert document.undo_stack.count() == 0
