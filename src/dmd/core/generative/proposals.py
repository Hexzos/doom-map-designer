"""Transient generation lifecycle. A readiness receipt is never commit authority."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from uuid import uuid4

from .contracts import GeneratedCandidate, GeneratorContext, GeneratorDiagnostic, GeneratorResult, ValidationState
from .registry import GeneratorRegistry, RegistryError
from .spatial import ConstraintReport, ConstraintState, SpatialGeometry, SpatialQueries


class ProposalState(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    STALE = "STALE"
    DISCARDED = "DISCARDED"


@dataclass(frozen=True)
class ProposalRequirements:
    minimum_clearance: float = 0.0
    require_reservations: bool = False

    def __post_init__(self):
        if type(self.minimum_clearance) not in (int, float) or not isfinite(self.minimum_clearance) or self.minimum_clearance < 0:
            raise ValueError("INVALID_PROPOSAL_CLEARANCE")
        if type(self.require_reservations) is not bool:
            raise ValueError("INVALID_RESERVATION_REQUIREMENT")


@dataclass(frozen=True)
class GenerationProposal:
    id: str
    result: GeneratorResult
    origin: GeneratorContext
    requirements: ProposalRequirements


@dataclass(frozen=True)
class ProposalAssessment:
    proposal_id: str
    state: ProposalState
    diagnostics: tuple[GeneratorDiagnostic, ...] = ()
    reports: tuple[ConstraintReport, ...] = ()
    checked_revision: str | None = None

    @property
    def ready_for_accept(self) -> bool:
        """Readiness at the last supplied capture, not a permit to mutate later."""
        return self.state is ProposalState.VALID and self.checked_revision is not None


@dataclass(frozen=True)
class GenerationPreview:
    proposal_id: str
    context_revision: str
    candidates: tuple[GeneratedCandidate, ...]


class GenerationProposalService:
    """One active transient proposal; replacement releases the previous payload.

    Discarded IDs are tombstones only. No project, scene, persistence or Undo is
    owned here. Call refresh with a fresh capture on relevant document changes.
    """

    def __init__(self, registry: GeneratorRegistry, geometry: SpatialGeometry):
        self.registry = registry
        self.geometry = geometry
        self._active: GenerationProposal | None = None
        self._assessment: ProposalAssessment | None = None
        self._preview: GenerationPreview | None = None
        self._discarded: set[str] = set()

    @property
    def active(self) -> GenerationProposal | None:
        return self._active

    @property
    def preview(self) -> GenerationPreview | None:
        return self._preview

    def create(self, result: GeneratorResult, origin: GeneratorContext,
               requirements: ProposalRequirements = ProposalRequirements()) -> GenerationProposal:
        if self._active is not None:
            self.cancel(self._active.id)
        proposal = GenerationProposal("proposal:" + str(uuid4()), result, origin, requirements)
        assessment = self._validate(proposal, fresh=False)
        self._active = proposal
        self._assessment = assessment
        return proposal

    def state(self, proposal_id: str) -> ProposalAssessment:
        """Cached observation only; the project adapter refreshes before reporting."""
        if proposal_id in self._discarded:
            return ProposalAssessment(proposal_id, ProposalState.DISCARDED)
        self._require_active(proposal_id)
        return self._assessment

    def _require_active(self, proposal_id: str) -> GenerationProposal:
        if self._active is None or self._active.id != proposal_id:
            raise KeyError(f"UNKNOWN_OR_DISCARDED_PROPOSAL: {proposal_id}")
        return self._active

    def cancel(self, proposal_id: str) -> ProposalAssessment:
        if proposal_id in self._discarded:
            return self.state(proposal_id)
        self._require_active(proposal_id)
        self._discarded.add(proposal_id)
        self._active = None
        self._assessment = None
        self._preview = None
        return self.state(proposal_id)

    def unavailable(self, proposal_id: str, message: str) -> ProposalAssessment:
        """Fail closed if a current capture cannot be obtained."""
        self._require_active(proposal_id)
        self._preview = None
        if self._assessment.state is not ProposalState.STALE:
            self._assessment = ProposalAssessment(proposal_id, ProposalState.INSUFFICIENT_INFORMATION,
                (GeneratorDiagnostic("CURRENT_CONTEXT_UNAVAILABLE", message, "WARNING"),))
        return self._assessment

    def refresh(self, proposal_id: str, current: GeneratorContext) -> ProposalAssessment:
        if proposal_id in self._discarded:
            return self.state(proposal_id)
        proposal = self._require_active(proposal_id)
        if self._assessment.state is ProposalState.STALE:
            return self._assessment
        if (current.project_id, current.relevant_revision) != (proposal.origin.project_id, proposal.origin.relevant_revision):
            self._assessment = ProposalAssessment(proposal_id, ProposalState.STALE,
                (GeneratorDiagnostic("PROPOSAL_CONTEXT_STALE", "Context changed; generate a new proposal."),))
        else:
            self._assessment = self._validate(proposal, fresh=True)
        if not self._assessment.ready_for_accept:
            self._preview = None
        return self._assessment

    def prepare_preview(self, proposal_id: str, current: GeneratorContext) -> GenerationPreview | None:
        assessment = self.refresh(proposal_id, current)
        if not assessment.ready_for_accept:
            return None
        proposal = self._require_active(proposal_id)
        self._preview = GenerationPreview(proposal.id, proposal.origin.relevant_revision, proposal.result.candidates)
        return self._preview

    def _validate(self, proposal: GenerationProposal, *, fresh: bool) -> ProposalAssessment:
        result, context = proposal.result, proposal.origin
        diagnostics = list(result.diagnostics)
        reports = []
        state = ProposalState.VALID
        if result.validation is ValidationState.INVALID:
            state = ProposalState.INVALID
        elif result.validation is ValidationState.NOT_EVALUATED:
            state = ProposalState.INSUFFICIENT_INFORMATION

        def invalid(code, message):
            nonlocal state
            state = ProposalState.INVALID
            diagnostics.append(GeneratorDiagnostic(code, message))

        if result.context_revision != context.relevant_revision or result.sources != context.sources:
            invalid("RESULT_CONTEXT_MISMATCH", "Result does not belong to its supplied source context.")
        try:
            generator = self.registry.get(result.generator_id, result.generator_version)
            raw = result.parameters.read()
            if not isinstance(raw, dict):
                raise ValueError("Parameters must be an object")
            normalized = generator.validate_parameters(raw)
            if normalized.parameters is None or normalized.parameters.values != result.parameters:
                invalid("RESULT_PARAMETERS_INVALID", "Result parameters are invalid or not normalized.")
            if context.scope not in generator.definition.scopes:
                invalid("RESULT_SCOPE_INVALID", "Generator does not support this scope.")
            prepared = generator.prepare_context(context)
            diagnostics.extend(prepared.diagnostics)
            if prepared.relevant_revision != context.relevant_revision:
                invalid("PREPARED_CONTEXT_MISMATCH", "Generator preparation changed the captured identity.")
            # Optional domain constraints supplement (never replace) the common
            # spatial checks. Run on every assessment, including fresh Accept.
            validate_candidates = getattr(generator, "validate_candidates", None)
            if validate_candidates is not None and normalized.parameters is not None:
                diagnostics.extend(validate_candidates(context, normalized.parameters, result.candidates))
        except (RegistryError, ValueError, TypeError) as exc:
            invalid("RESULT_CONTRACT_INVALID", str(exc))
            raw = {}
        if type(result.seed) is not int or not 0 <= result.seed < 2**64:
            invalid("RESULT_SEED_INVALID", "A valid deterministic seed is required.")
        if result.validation is ValidationState.VALID and not result.candidates:
            invalid("EMPTY_GENERATION_RESULT", "No candidates were provided.")
        if len({c.id for c in result.candidates}) != len(result.candidates):
            invalid("DUPLICATE_CANDIDATE_ID", "Candidate identities must be unique.")
        clearance = raw.get("minimum_clearance", 0)
        reservations = raw.get("require_reservations", False)
        try:
            normalized_requirements = ProposalRequirements(clearance, reservations)
        except ValueError as exc:
            invalid("INVALID_RESULT_REQUIREMENTS", str(exc))
            normalized_requirements = ProposalRequirements()
        queries = SpatialQueries(context, self.geometry)
        for candidate in result.candidates:
            if not candidate.sources or not set(candidate.sources).issubset(set(context.sources)):
                invalid("CANDIDATE_SOURCE_MISMATCH", candidate.id)
            try:
                self.geometry.bounds(candidate.to_brush())
                report = queries.evaluate(candidate,
                    minimum_clearance=max(proposal.requirements.minimum_clearance, normalized_requirements.minimum_clearance),
                    require_reservations=proposal.requirements.require_reservations or normalized_requirements.require_reservations)
                reports.append(report)
                diagnostics.extend(d for evaluation in report.evaluations for d in evaluation.diagnostics)
                if report.state is ConstraintState.VIOLATED:
                    state = ProposalState.INVALID
                elif report.state is ConstraintState.NOT_EVALUATED and state is ProposalState.VALID:
                    state = ProposalState.INSUFFICIENT_INFORMATION
            except (ValueError, TypeError) as exc:
                invalid("CANDIDATE_GEOMETRY_INVALID", f"{candidate.id}: {exc}")
        # Each candidate was checked against the captured world. Also prevent
        # overlapping candidates in the same proposal using the same CSG service.
        if state is ProposalState.VALID:
            for index, first in enumerate(result.candidates):
                for second in result.candidates[index + 1:]:
                    try:
                        if self.geometry.intersects(first.to_brush(), second.to_brush()):
                            invalid("CANDIDATE_COLLISION", f"{first.id}, {second.id}")
                    except ValueError as exc:
                        state = ProposalState.INSUFFICIENT_INFORMATION
                        diagnostics.append(GeneratorDiagnostic("CANDIDATE_PAIR_UNRESOLVED", str(exc), "WARNING"))
        if any(d.severity == "ERROR" for d in diagnostics):
            state = ProposalState.INVALID
        return ProposalAssessment(proposal.id, state, tuple(diagnostics), tuple(reports),
                                  context.relevant_revision if fresh and state is ProposalState.VALID else None)
