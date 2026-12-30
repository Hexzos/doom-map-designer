"""Verifiable transient preview adapter; deliberately no viewport or commit route."""

from dataclasses import dataclass

from dmd.core.generative.contracts import SemanticScope
from dmd.core.generative.proposals import GenerationProposalService, ProposalRequirements, ProposalState
from dmd.project.generative_context import capture_context
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.physical_editing import PlaneSolidService


@dataclass(frozen=True)
class PreviewWireframe:
    candidate_id: str
    vertices: tuple[tuple[float, float, float], ...]
    edges: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class PreviewFrame:
    proposal_id: str
    wireframes: tuple[PreviewWireframe, ...]
    replaced_wireframes: tuple[PreviewWireframe, ...] = ()
    pivot: tuple[float,float,float] | None = None


class GenerationPreviewSession:
    """Application-facing owner. Call status/prepare_preview on document changes.

    The live project and current grid/reservations are supplied per operation,
    never stored here. preview_frame is an immutable rendering payload, not a
    second PhysicalWorld. No public tool is added in M17.3.
    """

    def __init__(self, registry):
        self.replacement_ids = ()
        self.structural_selection = ()
        self.registry = registry
        self.lifecycle = GenerationProposalService(registry, ProjectSpatialGeometry())

    def generate(self, project, generator_id, version, values, *, scope: SemanticScope,
                 deck_id: str, grid_step: float, source_ids=(), seed=0,
                 requirements=ProposalRequirements(), connector_reservations=None, replacement_ids=(), structural_selection=()):
        # Clear old preview even if generation of replacement raises an error.
        if self.lifecycle.active:
            self.cancel(self.lifecycle.active.id)
        self.replacement_ids = tuple(sorted(replacement_ids))
        self.structural_selection = tuple(structural_selection)
        if self.replacement_ids:
            from dmd.project.generation_regeneration import regeneration_set
            confirmed, _ = regeneration_set(project, self.replacement_ids)
            if confirmed != self.replacement_ids:
                raise ValueError("REGENERATION_SET_MISMATCH")
        context = capture_context(project, scope=scope, deck_id=deck_id, grid_step=grid_step,
                                  source_ids=source_ids, connector_reservations=connector_reservations, replacement_ids=self.replacement_ids, structural_selection=self.structural_selection)
        result = self.registry.execute(generator_id, version, context, values, seed=seed)
        return self.lifecycle.create(result, context, requirements)

    def _current(self, project, grid_step, connector_reservations):
        if self.replacement_ids:
            from dmd.project.generation_regeneration import regeneration_set
            confirmed, _ = regeneration_set(project, self.replacement_ids)
            if confirmed != self.replacement_ids:
                raise ValueError("REGENERATION_SET_MISMATCH")
        origin = self.lifecycle.active.origin
        deck = origin.deck.read()
        return capture_context(project, scope=origin.scope, deck_id=deck["id"], grid_step=grid_step,
                               source_ids=tuple(s.semantic_id for s in origin.sources) if origin.scope is SemanticScope.SELECTED else (),
                               connector_reservations=connector_reservations, replacement_ids=self.replacement_ids, structural_selection=self.structural_selection)

    def status(self, proposal_id, project, *, grid_step, connector_reservations=None):
        cached = self.lifecycle.state(proposal_id)
        if cached.state is ProposalState.DISCARDED:
            return cached
        try:
            current = self._current(project, grid_step, connector_reservations)
        except (ValueError, TypeError, KeyError) as exc:
            return self.lifecycle.unavailable(proposal_id, str(exc))
        return self.lifecycle.refresh(proposal_id, current)

    def prepare_preview(self, proposal_id, project, *, grid_step, connector_reservations=None):
        if self.lifecycle.state(proposal_id).state is ProposalState.DISCARDED:
            return None
        try:
            current = self._current(project, grid_step, connector_reservations)
        except (ValueError, TypeError, KeyError) as exc:
            self.lifecycle.unavailable(proposal_id, str(exc))
            return None
        self.lifecycle.prepare_preview(proposal_id, current)
        return self.preview_frame

    @property
    def preview_frame(self):
        preview = self.lifecycle.preview
        if preview is None:
            return None
        wireframes = []
        for candidate in preview.candidates:
            metrics = PlaneSolidService().analyze(candidate.to_brush()).metrics
            wireframes.append(PreviewWireframe(candidate.id, metrics.vertices, metrics.edges))
        replaced = ()
        if self.structural_selection:
            from dmd.project.structural_replacement import selected_structural_brush
            _,slab,_=selected_structural_brush(self.lifecycle.active.origin)
            metrics=PlaneSolidService().analyze(slab).metrics
            replaced=(PreviewWireframe(self.structural_selection[1],metrics.vertices,metrics.edges),)
        return PreviewFrame(preview.proposal_id, tuple(wireframes), replaced)

    def cancel(self, proposal_id):
        return self.lifecycle.cancel(proposal_id)
