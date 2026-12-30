"""Transient lifecycle acceptance, including real native save and MAP export."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import subprocess
import sys

import pytest
from PySide6.QtGui import QUndoCommand, QUndoStack

from dmd.core.deck import Deck
from dmd.core.generative.contracts import FrozenJSON, GeneratedCandidate, SemanticScope, ValidationState
from dmd.core.generative.proposals import GenerationProposalService, ProposalRequirements, ProposalState as S
from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.persistence import DmdProjectStore, serialize_project
from dmd.project._generative_probe import InternalBoxProbe
from dmd.project.generative_context import capture_context
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.model import DMDProject, PhysicalObject, SemanticObject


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


def capture(p):
    return capture_context(p, scope=SemanticScope.SELECTED, deck_id="deck:d", grid_step=16, source_ids=("room:r",))


def generate(session, p, values=None, **kwargs):
    return session.generate(p, "dmd.internal.box_probe", "1.1.0", values or {},
                            scope=SemanticScope.SELECTED, deck_id="deck:d", grid_step=16,
                            source_ids=("room:r",), seed=17, **kwargs)


def result(p):
    ctx = capture(p)
    return registry().execute("dmd.internal.box_probe", "1.1.0", ctx, {}, seed=17), ctx


def test_generate_proposal_preview_is_immutable_and_does_not_change_project_or_undo():
    p = project()
    before = deepcopy(p)
    stack = QUndoStack()
    stack.push(QUndoCommand("Existing history"))
    history = (stack.count(), stack.index(), stack.undoText())
    session = GenerationPreviewSession(registry())
    proposal = generate(session, p)
    assert session.lifecycle.state(proposal.id).state is S.VALID
    assert not session.lifecycle.state(proposal.id).ready_for_accept  # No fresh capture yet.
    frame = session.prepare_preview(proposal.id, p, grid_step=16)
    assert frame.proposal_id == proposal.id
    assert len(frame.wireframes[0].vertices) == 8
    assert len(frame.wireframes[0].edges) == 12
    assert session.status(proposal.id, p, grid_step=16).ready_for_accept
    assert p == before
    assert (stack.count(), stack.index(), stack.undoText()) == history
    with pytest.raises(FrozenInstanceError):
        proposal.id = "changed"
    with pytest.raises(FrozenInstanceError):
        frame.wireframes = ()
    proposal.result.candidates[0].to_brush().planes.clear()
    proposal.result.parameters.read()["size_steps"] = 4
    assert session.preview_frame == frame


def test_parameter_change_replaces_preview_and_discards_old_payload():
    p = project()
    session = GenerationPreviewSession(registry())
    first = generate(session, p)
    old_frame = session.prepare_preview(first.id, p, grid_step=16)
    second = generate(session, p, {"size_steps": 2})
    assert second.id != first.id and session.preview_frame is None
    assert session.lifecycle.state(first.id).state is S.DISCARDED
    new_frame = session.prepare_preview(second.id, p, grid_step=16)
    assert new_frame.wireframes != old_frame.wireframes
    assert new_frame.proposal_id == second.id and session.lifecycle.active == second
    session.cancel(first.id)  # Late Cancel for the old request must not clear the new one.
    assert session.preview_frame == new_frame


def test_cancel_is_idempotent_and_releases_service_owned_geometry():
    p = project()
    before = serialize_project(p)
    session = GenerationPreviewSession(registry())
    proposal = generate(session, p)
    session.prepare_preview(proposal.id, p, grid_step=16)
    assert session.cancel(proposal.id).state is S.DISCARDED
    assert session.cancel(proposal.id).state is S.DISCARDED
    assert session.lifecycle.active is None and session.lifecycle.preview is None and session.preview_frame is None
    assert session.prepare_preview(proposal.id, p, grid_step=16) is None
    assert not session.status(proposal.id, p, grid_step=16).ready_for_accept
    assert serialize_project(p) == before


@pytest.mark.parametrize("change", ["source", "physical", "opening", "relation", "project", "deck"])
def test_relevant_edits_make_proposal_stale_and_hide_preview(change):
    p = project()
    session = GenerationPreviewSession(registry())
    proposal = generate(session, p)
    session.prepare_preview(proposal.id, p, grid_step=16)
    if change == "source":
        p.semantic_world.objects[0].height = 144
    elif change == "physical":
        p.physical_world.objects.append(PhysicalObject("p:new", "New", "BRUSH_GROUP", (create_box_brush(256, 256, 0, 272, 272, 16),)))
    elif change == "opening":
        p.physical_world.openings.append({"id": "opening:new", "bounds": [64, 64, 0, 80, 80, 96]})
    elif change == "relation":
        p.semantic_world.relationships.append({"id": "relationship:new", "source_id": "room:r", "target_id": "other"})
    elif change == "project":
        p.identity = replace(p.identity, id="project:other")
    else:
        p.decks[0].base_z = 16
    state = session.status(proposal.id, p, grid_step=16)
    assert state.state is S.STALE and not state.ready_for_accept
    assert session.preview_frame is None and session.prepare_preview(proposal.id, p, grid_step=16) is None


def test_grid_change_is_stale_and_stale_does_not_revive_after_restore():
    p = project()
    session = GenerationPreviewSession(registry())
    proposal = generate(session, p)
    assert session.status(proposal.id, p, grid_step=8).state is S.STALE
    assert session.status(proposal.id, p, grid_step=16).state is S.STALE
    replacement = generate(session, p)
    assert session.status(replacement.id, p, grid_step=16).ready_for_accept


def test_capture_failure_fails_closed_and_removes_preview():
    p = project()
    session = GenerationPreviewSession(registry())
    proposal = generate(session, p)
    session.prepare_preview(proposal.id, p, grid_step=16)
    state = session.status(proposal.id, p, grid_step=0)
    assert state.state is S.INSUFFICIENT_INFORMATION and not state.ready_for_accept
    assert session.preview_frame is None


@pytest.mark.parametrize("validation,expected", [(ValidationState.INVALID, S.INVALID),
                                                (ValidationState.NOT_EVALUATED, S.INSUFFICIENT_INFORMATION)])
def test_initial_invalid_or_incomplete_result_cannot_be_promoted(validation, expected):
    generated, ctx = result(project())
    service = GenerationProposalService(registry(), ProjectSpatialGeometry())
    proposal = service.create(replace(generated, validation=validation), ctx)
    assert service.refresh(proposal.id, ctx).state is expected
    assert service.prepare_preview(proposal.id, ctx) is None


def test_missing_required_reservations_cannot_pass_even_if_result_says_valid():
    generated, ctx = result(project())
    assert generated.valid
    service = GenerationProposalService(registry(), ProjectSpatialGeometry())
    proposal = service.create(generated, ctx, ProposalRequirements(require_reservations=True))
    assessment = service.refresh(proposal.id, ctx)
    assert assessment.state is S.INSUFFICIENT_INFORMATION
    assert assessment.reports and not assessment.ready_for_accept


def test_forged_valid_candidate_is_spatially_revalidated():
    generated, ctx = result(project())
    outside = GeneratedCandidate.from_brush("outside", generated.sources, create_box_brush(256, 256, 0, 272, 272, 16))
    service = GenerationProposalService(registry(), ProjectSpatialGeometry())
    proposal = service.create(replace(generated, candidates=(outside,)), ctx)
    state = service.refresh(proposal.id, ctx)
    assert state.state is S.INVALID
    assert "OUTSIDE_SCOPE" in {d.code for d in state.diagnostics}
    assert service.prepare_preview(proposal.id, ctx) is None


def test_normalized_clearance_cannot_be_relaxed_by_caller_defaults():
    p = project()
    p.physical_world.objects.append(PhysicalObject("wall", "Wall", "BRUSH_GROUP", (create_box_brush(0, 32, 0, 128, 48, 128),)))
    generated, ctx = result(p)
    assert generated.valid
    parameters = generated.parameters.read()
    parameters["minimum_clearance"] = 17.0
    service = GenerationProposalService(registry(), ProjectSpatialGeometry())
    proposal = service.create(replace(generated, parameters=FrozenJSON.capture(parameters)), ctx)
    state = service.refresh(proposal.id, ctx)
    assert state.state is S.INVALID
    assert "INSUFFICIENT_CLEARANCE" in {d.code for d in state.diagnostics}


@pytest.mark.parametrize("field", ["context", "sources", "parameters", "seed", "version", "empty"])
def test_result_contract_mismatch_cannot_prepare_for_accept(field):
    generated, ctx = result(project())
    updates = {
        "context": {"context_revision": "other"}, "sources": {"sources": ()},
        "parameters": {"parameters": FrozenJSON.capture({"size_steps": 99})},
        "seed": {"seed": None}, "version": {"generator_version": "99.0.0"}, "empty": {"candidates": ()},
    }
    service = GenerationProposalService(registry(), ProjectSpatialGeometry())
    proposal = service.create(replace(generated, **updates[field]), ctx)
    assert service.refresh(proposal.id, ctx).state is S.INVALID
    assert service.prepare_preview(proposal.id, ctx) is None


def test_candidates_are_checked_against_each_other():
    generated, ctx = result(project())
    duplicate_geometry = replace(generated.candidates[0], id="different-id")
    service = GenerationProposalService(registry(), ProjectSpatialGeometry())
    proposal = service.create(replace(generated, candidates=(*generated.candidates, duplicate_geometry)), ctx)
    assessment = service.refresh(proposal.id, ctx)
    assert assessment.state is S.INVALID
    assert "CANDIDATE_COLLISION" in {d.code for d in assessment.diagnostics}


def test_failed_replacement_never_leaves_previous_preview_active():
    p = project()
    session = GenerationPreviewSession(registry())
    old = generate(session, p)
    session.prepare_preview(old.id, p, grid_step=16)
    invalid = generate(session, p, {"size_steps": 99})
    assert session.preview_frame is None
    assert session.lifecycle.state(old.id).state is S.DISCARDED
    assert session.status(invalid.id, p, grid_step=16).state is S.INVALID


def test_generator_preparation_is_rechecked_not_just_result_flag():
    class GatedProbe(InternalBoxProbe):
        blocked = False

        def prepare_context(self, context):
            prepared = super().prepare_context(context)
            if self.blocked:
                from dmd.core.generative.contracts import GeneratorDiagnostic
                return replace(prepared, diagnostics=(*prepared.diagnostics, GeneratorDiagnostic("GENERATOR_BLOCKED", "Unavailable")))
            return prepared

    p = project()
    generator = GatedProbe()
    generators = GeneratorRegistry()
    generators.register(generator)
    session = GenerationPreviewSession(generators)
    proposal = generate(session, p)
    assert session.prepare_preview(proposal.id, p, grid_step=16)
    generator.blocked = True
    assert session.status(proposal.id, p, grid_step=16).state is S.INVALID
    assert session.preview_frame is None


def test_registry_error_during_replacement_clears_previous_preview():
    p = project()
    session = GenerationPreviewSession(registry())
    first = generate(session, p)
    session.prepare_preview(first.id, p, grid_step=16)
    with pytest.raises(ValueError, match="UNKNOWN_GENERATOR"):
        session.generate(p, "missing", "1.0.0", {}, scope=SemanticScope.SELECTED,
                         deck_id="deck:d", grid_step=16, source_ids=("room:r",))
    assert session.lifecycle.active is None and session.preview_frame is None


def test_save_reload_and_map_export_exclude_live_preview(tmp_path):
    p = project()
    p.physical_world.objects.append(PhysicalObject("physical:existing", "Existing", "BRUSH_GROUP",
                                                 (create_box_brush(256, 256, 0, 272, 272, 16),)))
    store, exporter = DmdProjectStore(), Doom3MapExporter()
    path = tmp_path / "project.dmd"
    store.save(p, path)
    saved_before = path.read_bytes()
    baseline = exporter.export_project(p.as_map_project(), tmp_path / "before.map",
                                       include_player_start=False, include_light=False).read_bytes()
    session = GenerationPreviewSession(registry())
    proposal = generate(session, p)
    assert session.prepare_preview(proposal.id, p, grid_step=16)
    store.save(p, path)
    during = exporter.export_project(p.as_map_project(), tmp_path / "during.map",
                                     include_player_start=False, include_light=False).read_bytes()
    assert path.read_bytes() == saved_before and during == baseline
    restored = store.open(path)
    assert len(restored.physical_world.objects) == 1
    assert during.count(b"brushDef3") == 1
    assert proposal.id.encode() not in saved_before and b"candidate:" not in during
    assert session.preview_frame is not None  # Saving/export did not cancel it either.


def test_core_lifecycle_imports_without_qt_or_project_modules():
    script = '''
import sys
class BlockUI:
    def find_spec(self, name, *args):
        if name.startswith(("PySide6", "dmd.project")):
            raise AssertionError(name)
sys.meta_path.insert(0, BlockUI())
from dmd.core.generative.proposals import GenerationProposalService, ProposalRequirements
assert ProposalRequirements().minimum_clearance == 0
'''
    subprocess.run([sys.executable, "-c", script], check=True, capture_output=True, text=True)
