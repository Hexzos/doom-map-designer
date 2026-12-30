"""Strict scalar declarations and stable normalization, without an editor."""

from dataclasses import dataclass
from math import isfinite
from typing import Mapping

from .contracts import FrozenJSON, GeneratorDiagnostic

Scalar = int | float | bool | str


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    value_type: type
    default: Scalar
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[Scalar, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "choices", tuple(self.choices))
        if not self.name or self.value_type not in (int, float, bool, str):
            raise ValueError("INVALID_PARAMETER_DECLARATION")
        if self.minimum is not None or self.maximum is not None:
            if self.value_type not in (int, float):
                raise ValueError("NON_NUMERIC_PARAMETER_BOUNDS")
            if any(type(v) not in (int, float) or not isfinite(v)
                   for v in (self.minimum, self.maximum) if v is not None):
                raise ValueError("INVALID_PARAMETER_BOUNDS")
            if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
                raise ValueError("INVALID_PARAMETER_BOUNDS")
        for value in self.choices:
            self.normalize(value)
        self.normalize(self.default)

    def normalize(self, value: Scalar) -> Scalar:
        if self.value_type is float and type(value) in (int, float):
            value = float(value)
        elif type(value) is not self.value_type:
            raise ValueError(f"{self.name}: expected {self.value_type.__name__}")
        if type(value) in (int, float):
            if not isfinite(value):
                raise ValueError(f"{self.name}: value must be finite")
            if self.minimum is not None and value < self.minimum:
                raise ValueError(f"{self.name}: below minimum {self.minimum}")
            if self.maximum is not None and value > self.maximum:
                raise ValueError(f"{self.name}: above maximum {self.maximum}")
            if type(value) is float and value == 0:
                value = 0.0
        if self.choices and value not in self.choices:
            raise ValueError(f"{self.name}: unsupported choice")
        return value


@dataclass(frozen=True)
class GeneratorParameters:
    values: FrozenJSON

    def __getitem__(self, key: str) -> Scalar:
        return self.values.read()[key]


@dataclass(frozen=True)
class ParameterValidation:
    parameters: GeneratorParameters | None
    diagnostics: tuple[GeneratorDiagnostic, ...] = ()


def normalize_parameters(specs: tuple[ParameterSpec, ...], values: Mapping[str, Scalar]) -> ParameterValidation:
    diagnostics = []
    normalized = {}
    names = {spec.name for spec in specs}
    if len(names) != len(specs):
        raise ValueError("DUPLICATE_PARAMETER_NAME")
    for name in sorted(set(values) - names, key=str):
        diagnostics.append(GeneratorDiagnostic("UNKNOWN_PARAMETER", f"Unknown parameter: {name}"))
    for spec in sorted(specs, key=lambda item: item.name):
        try:
            normalized[spec.name] = spec.normalize(values.get(spec.name, spec.default))
        except (ValueError, OverflowError) as exc:
            diagnostics.append(GeneratorDiagnostic("INVALID_PARAMETER", str(exc)))
    return ParameterValidation(None, tuple(diagnostics)) if diagnostics else ParameterValidation(
        GeneratorParameters(FrozenJSON.capture(normalized)))
