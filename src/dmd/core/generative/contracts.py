"""Immutable proposals, not project persistence or physical commit authority."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from math import isfinite
from typing import Any

from dmd.core.geometry import Brush, Plane, SurfaceState


@dataclass(frozen=True)
class FrozenJSON:
    """Canonical JSON value; every read returns an independent value tree."""

    text: str

    def __post_init__(self) -> None:
        value = json.loads(self.text)
        object.__setattr__(self, "text", json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False))

    @classmethod
    def capture(cls, value: Any) -> FrozenJSON:
        return cls(json.dumps(value, sort_keys=True, allow_nan=False))

    def read(self) -> Any:
        return json.loads(self.text)

    @property
    def fingerprint(self) -> str:
        return sha256(self.text.encode("utf-8")).hexdigest()


class SemanticScope(str, Enum):
    SELECTED = "SELECTED"
    DECK = "DECK"


class ValidationState(str, Enum):
    NOT_EVALUATED = "NOT_EVALUATED"
    VALID = "VALID"
    INVALID = "INVALID"


@dataclass(frozen=True)
class GeneratorDiagnostic:
    code: str
    message: str
    severity: str = "ERROR"
    source_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_ids", tuple(self.source_ids))


@dataclass(frozen=True)
class SourceReference:
    semantic_id: str
    revision: int
    source_id: str | None = None
    source_object_id: str | None = None


@dataclass(frozen=True)
class GeneratorContext:
    project_id: str
    relevant_revision: str
    scope: SemanticScope
    sources: tuple[SourceReference, ...]
    # Existing model/resolver data captured as values, not competing models.
    semantic_objects: FrozenJSON
    deck: FrozenJSON
    grid_step: float
    spatial: FrozenJSON
    constraints: FrozenJSON
    diagnostics: tuple[GeneratorDiagnostic, ...] = ()

    # Optional M17.2 adapter payload; older contexts remain constructible.
    query_data: FrozenJSON | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "scope", SemanticScope(self.scope))
        object.__setattr__(self, "sources", tuple(self.sources))
        object.__setattr__(self, "diagnostics", tuple(self.diagnostics))
        if not self.project_id or not self.relevant_revision:
            raise ValueError("CONTEXT_IDENTITY_REQUIRED")
        if type(self.grid_step) not in (int, float) or not isfinite(self.grid_step) or self.grid_step <= 0:
            raise ValueError("INVALID_GRID_STEP")


@dataclass(frozen=True)
class GeneratedCandidate:
    """Frozen existing Brush components; conversion always returns a new Brush."""

    id: str
    sources: tuple[SourceReference, ...]
    planes: tuple[Plane, ...]
    surfaces: tuple[SurfaceState, ...]
    material: str

    def __post_init__(self) -> None:
        for name in ("sources", "planes", "surfaces"):
            object.__setattr__(self, name, tuple(getattr(self, name)))

    @classmethod
    def from_brush(cls, candidate_id: str, sources: tuple[SourceReference, ...], brush: Brush) -> GeneratedCandidate:
        return cls(candidate_id, sources, tuple(brush.planes), tuple(brush.surfaces), brush.material)

    def to_brush(self) -> Brush:
        return Brush(list(self.planes), self.material, list(self.surfaces))


@dataclass(frozen=True)
class GeneratorResult:
    generator_id: str
    generator_version: str
    context_revision: str
    seed: int | None
    parameters: FrozenJSON
    sources: tuple[SourceReference, ...]
    candidates: tuple[GeneratedCandidate, ...] = ()
    diagnostics: tuple[GeneratorDiagnostic, ...] = ()
    validation: ValidationState = ValidationState.NOT_EVALUATED

    def __post_init__(self) -> None:
        for name in ("sources", "candidates", "diagnostics"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        object.__setattr__(self, "validation", ValidationState(self.validation))

    @property
    def valid(self) -> bool:
        return self.validation is ValidationState.VALID and not any(
            d.severity == "ERROR" for d in self.diagnostics)
