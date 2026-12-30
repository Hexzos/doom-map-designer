"""Explicit per-owner registry and a side-effect-free execution boundary."""

from dataclasses import dataclass
import re
from typing import Mapping, Protocol

from .contracts import (
    FrozenJSON, GeneratorContext, GeneratorDiagnostic, GeneratorResult,
    SemanticScope, ValidationState,
)
from .parameters import GeneratorParameters, ParameterSpec, ParameterValidation, Scalar


@dataclass(frozen=True)
class GeneratorDefinition:
    id: str
    version: str
    parameters: tuple[ParameterSpec, ...]
    scopes: tuple[SemanticScope, ...]
    capabilities: tuple[str, ...] = ("DETERMINISTIC", "PREVIEW")
    contract_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "parameters", tuple(self.parameters))
        object.__setattr__(self, "scopes", tuple(SemanticScope(s) for s in self.scopes))
        object.__setattr__(self, "capabilities", tuple(self.capabilities))
        if not re.fullmatch(r"[a-z][a-z0-9_.-]*", self.id):
            raise ValueError("INVALID_GENERATOR_ID")
        if not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", self.version):
            raise ValueError("INVALID_GENERATOR_VERSION")
        if len({p.name for p in self.parameters}) != len(self.parameters):
            raise ValueError("DUPLICATE_PARAMETER_NAME")
        if not self.scopes:
            raise ValueError("GENERATOR_SCOPE_REQUIRED")


class Generator(Protocol):
    @property
    def definition(self) -> GeneratorDefinition: ...

    def validate_parameters(self, values: Mapping[str, Scalar]) -> ParameterValidation: ...

    def prepare_context(self, context: GeneratorContext) -> GeneratorContext:
        """Validate/refine the captured context without access to a live project."""
        ...

    def generate(self, context: GeneratorContext, parameters: GeneratorParameters, seed: int) -> GeneratorResult: ...


class RegistryError(ValueError):
    pass


class GeneratorRegistry:
    """One exact version per ID; migrations/version fallback require explicit policy."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[GeneratorDefinition, Generator]] = {}

    def register(self, generator: Generator) -> None:
        definition = generator.definition
        if type(definition.contract_version) is not int or definition.contract_version != 1:
            raise RegistryError("INCOMPATIBLE_CONTRACT_VERSION")
        if definition.id in self._entries:
            raise RegistryError(f"DUPLICATE_GENERATOR_ID: {definition.id}")
        self._entries[definition.id] = (definition, generator)

    def get(self, generator_id: str, version: str) -> Generator:
        if generator_id not in self._entries:
            raise RegistryError(f"UNKNOWN_GENERATOR: {generator_id}")
        definition, generator = self._entries[generator_id]
        if definition.version != version:
            raise RegistryError(f"INCOMPATIBLE_GENERATOR_VERSION: {generator_id}@{version}")
        if generator.definition != definition:
            raise RegistryError("REGISTERED_DEFINITION_CHANGED")
        return generator

    def definitions(self) -> tuple[GeneratorDefinition, ...]:
        return tuple(self._entries[key][0] for key in sorted(self._entries))

    def execute(self, generator_id: str, version: str, context: GeneratorContext,
                values: Mapping[str, Scalar], *, seed: int = 0) -> GeneratorResult:
        generator = self.get(generator_id, version)
        definition = generator.definition
        parameters = generator.validate_parameters(values)
        diagnostics = list(context.diagnostics) + list(parameters.diagnostics)
        if context.scope not in definition.scopes:
            diagnostics.append(GeneratorDiagnostic("UNSUPPORTED_SCOPE", context.scope.value))
        valid_seed = type(seed) is int and 0 <= seed < 2**64
        if not valid_seed:
            diagnostics.append(GeneratorDiagnostic("INVALID_SEED", "Seed must be an unsigned 64-bit integer."))
        if any(d.severity == "ERROR" for d in diagnostics) or parameters.parameters is None:
            return GeneratorResult(generator_id, version, context.relevant_revision, seed if valid_seed else None,
                                   parameters.parameters.values if parameters.parameters else FrozenJSON.capture({}),
                                   context.sources, diagnostics=tuple(diagnostics),
                                   validation=ValidationState.INVALID)
        prepared = generator.prepare_context(context)
        if any(d.severity == "ERROR" for d in prepared.diagnostics):
            return GeneratorResult(generator_id, version, prepared.relevant_revision, seed,
                                   parameters.parameters.values, prepared.sources,
                                   diagnostics=prepared.diagnostics, validation=ValidationState.INVALID)
        return generator.generate(prepared, parameters.parameters, seed)
