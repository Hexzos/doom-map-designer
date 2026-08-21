"""Validated global authoring guidance with non-destructive user overrides."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from enum import Enum
import json
from math import isfinite
from numbers import Real
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from dmd.core.config import DEFAULT_GRID_SIZE
from dmd.core.height_profile import DOOM3_HEIGHT_PROFILES
from dmd.core.height_profile import BuiltInHeight, CustomHeight, HeightSelection


ALLOWED_GRIDS = (0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64, 128, 256)
AUTHORING_PROFILE_SCHEMA_VERSION = "1.0.0"
AUTHORING_PROFILE_VERSION = "1.0.0"
DEFAULT_COMPLEX_STRUCTURAL_GRID = 8
DEFAULT_FINE_PRECISION_THRESHOLD = 4
DEFAULT_THICKNESS_GUIDANCE = (8.0, 16.0, 32.0)


class DiagnosticSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ProfileDiagnostic:
    severity: DiagnosticSeverity
    code: str
    path: str
    message: str
    fallback_applied: bool
    original_value: Any = None
    effective_value: Any = None


@dataclass(frozen=True)
class GridPolicy:
    primary_structural: float = DEFAULT_GRID_SIZE
    complex_structural: float = DEFAULT_COMPLEX_STRUCTURAL_GRID
    adaptive_fallback: bool = True
    fine_precision_threshold: float = DEFAULT_FINE_PRECISION_THRESHOLD


@dataclass(frozen=True)
class AuthoringProfile:
    schema_version: str
    profile_version: str
    id: str
    height_guidance: tuple[float, ...]
    custom_height_allowed: bool
    grid: GridPolicy
    thickness_guidance: tuple[float, ...]
    evidence_semantics: Mapping[str, str]


BUILT_IN_DOOM3_AUTHORING_PROFILE = AuthoringProfile(
    schema_version=AUTHORING_PROFILE_SCHEMA_VERSION,
    profile_version=AUTHORING_PROFILE_VERSION,
    id="doom3_authoring",
    height_guidance=tuple(profile.clear_height for profile in DOOM3_HEIGHT_PROFILES.values()),
    custom_height_allowed=True,
    grid=GridPolicy(),
    thickness_guidance=DEFAULT_THICKNESS_GUIDANCE,
    evidence_semantics=MappingProxyType({
        "height_guidance": "DOOM3_MEASURED_GUIDANCE",
        "grid_policy": "DMD_AUTHORING_POLICY",
        "thickness_guidance": "DOOM3_MEASURED_GUIDANCE",
        "engine_requirement": "NONE",
        "gameplay_requirement": "NONE",
    }),
)


@dataclass(frozen=True)
class ProfileLoadResult:
    built_in: AuthoringProfile
    effective: AuthoringProfile
    original_override: Mapping[str, Any] | None
    diagnostics: tuple[ProfileDiagnostic, ...]


def selection_from_guidance(
    profile: AuthoringProfile, clear_height: Real,
) -> HeightSelection:
    """Bridge validated global guidance to the M8.1.3 object selection model."""
    resolved = _positive_number(clear_height)
    if resolved is None or resolved not in profile.height_guidance:
        raise ValueError("clear_height is not present in the effective height guidance")
    for profile_id, built_in in DOOM3_HEIGHT_PROFILES.items():
        if built_in.clear_height == resolved:
            return BuiltInHeight(profile_id)
    return CustomHeight(resolved)


def _diagnostic(code, path, message, fallback, original=None, effective=None,
                severity=DiagnosticSeverity.ERROR):
    return ProfileDiagnostic(severity, code, path, message, fallback, original, effective)


def _positive_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    result = float(value)
    return result if isfinite(result) and result > 0 else None


def _validated_list(value: Any, path: str, fallback: tuple[float, ...], diagnostics,
                    *, normalize=True) -> tuple[float, ...]:
    if not isinstance(value, list) or not value:
        diagnostics.append(_diagnostic(
            "PROFILE_INVALID_VALUE", path, "Expected a non-empty list of positive finite numbers.",
            True, value, fallback))
        return fallback
    values = [_positive_number(item) for item in value]
    if any(item is None for item in values):
        diagnostics.append(_diagnostic(
            "PROFILE_INVALID_VALUE", path, "Every value must be numeric, finite, and greater than zero.",
            True, value, fallback))
        return fallback
    resolved = tuple(sorted(set(values))) if normalize else tuple(values)
    if len(resolved) != len(values):
        diagnostics.append(_diagnostic(
            "PROFILE_DUPLICATES_NORMALIZED", path,
            "Duplicate values were removed and ordering was normalized.", False,
            value, resolved, DiagnosticSeverity.INFO))
    return resolved


def _validated_grid(value: Any, path: str, fallback: float, diagnostics) -> float:
    number = _positive_number(value)
    if number is None or number not in ALLOWED_GRIDS:
        diagnostics.append(_diagnostic(
            "PROFILE_INVALID_VALUE", path,
            "Grid must be a supported positive power-of-two DoomEdit/DMD grid.",
            True, value, fallback))
        return fallback
    if number <= 4:
        diagnostics.append(_diagnostic(
            "PROFILE_FINE_GRID", path,
            "Fine grid is valid but intended for explicit precision work.",
            False, value, number, DiagnosticSeverity.WARNING))
    return number


def _unknown_fields(data: Mapping[str, Any], allowed: set[str], prefix: str, diagnostics):
    for key in sorted(set(data)-allowed):
        path = f"{prefix}.{key}" if prefix else key
        diagnostics.append(_diagnostic(
            "PROFILE_UNKNOWN_FIELD", path, "Unknown field ignored.", False,
            data[key], None, DiagnosticSeverity.WARNING))


def apply_authoring_override(override: Mapping[str, Any] | None) -> ProfileLoadResult:
    """Merge independently valid properties without mutating either input/defaults."""
    built_in = BUILT_IN_DOOM3_AUTHORING_PROFILE
    if override is None:
        return ProfileLoadResult(built_in, built_in, None, ())
    original = deepcopy(dict(override))
    diagnostics: list[ProfileDiagnostic] = []
    _unknown_fields(override, {"schema_version", "profile_version", "id", "vertical", "grid",
                               "thickness", "requirements"}, "", diagnostics)
    height_guidance = built_in.height_guidance
    custom_allowed = built_in.custom_height_allowed
    grid = built_in.grid
    thickness = built_in.thickness_guidance

    vertical = override.get("vertical")
    if vertical is not None:
        if not isinstance(vertical, Mapping):
            diagnostics.append(_diagnostic("PROFILE_INVALID_VALUE", "vertical",
                "Expected an object.", True, vertical,
                {"height_guidance": height_guidance, "custom_height_allowed": custom_allowed}))
        else:
            _unknown_fields(vertical, {"height_guidance", "custom_height_allowed", "evidence"}, "vertical", diagnostics)
            if "height_guidance" in vertical:
                height_guidance = _validated_list(vertical["height_guidance"],
                    "vertical.height_guidance", height_guidance, diagnostics)
            if "custom_height_allowed" in vertical:
                value = vertical["custom_height_allowed"]
                if isinstance(value, bool):
                    custom_allowed = value
                else:
                    diagnostics.append(_diagnostic("PROFILE_INVALID_VALUE",
                        "vertical.custom_height_allowed", "Expected a boolean.", True,
                        value, custom_allowed))

    grid_data = override.get("grid")
    if grid_data is not None:
        if not isinstance(grid_data, Mapping):
            diagnostics.append(_diagnostic("PROFILE_INVALID_VALUE", "grid",
                "Expected an object.", True, grid_data, asdict(grid)))
        else:
            _unknown_fields(grid_data, {"primary_structural", "complex_structural",
                "adaptive_fallback", "fine_precision_threshold", "evidence"}, "grid", diagnostics)
            primary = (_validated_grid(grid_data["primary_structural"],
                       "grid.primary_structural", grid.primary_structural, diagnostics)
                       if "primary_structural" in grid_data else grid.primary_structural)
            complex_grid = (_validated_grid(grid_data["complex_structural"],
                            "grid.complex_structural", grid.complex_structural, diagnostics)
                            if "complex_structural" in grid_data else grid.complex_structural)
            fine = (_validated_grid(grid_data["fine_precision_threshold"],
                    "grid.fine_precision_threshold", grid.fine_precision_threshold, diagnostics)
                    if "fine_precision_threshold" in grid_data else grid.fine_precision_threshold)
            adaptive = grid.adaptive_fallback
            if "adaptive_fallback" in grid_data:
                value = grid_data["adaptive_fallback"]
                if isinstance(value, bool):
                    adaptive = value
                else:
                    diagnostics.append(_diagnostic("PROFILE_INVALID_VALUE",
                        "grid.adaptive_fallback", "Expected a boolean.", True, value, adaptive))
            grid = GridPolicy(primary, complex_grid, adaptive, fine)

    thickness_data = override.get("thickness")
    if thickness_data is not None:
        if not isinstance(thickness_data, Mapping):
            diagnostics.append(_diagnostic("PROFILE_INVALID_VALUE", "thickness",
                "Expected an object.", True, thickness_data, {"guidance": thickness}))
        else:
            _unknown_fields(thickness_data, {"guidance", "independent_from_grid", "evidence"}, "thickness", diagnostics)
            if "guidance" in thickness_data:
                thickness = _validated_list(thickness_data["guidance"],
                    "thickness.guidance", thickness, diagnostics)

    effective = replace(built_in, height_guidance=height_guidance,
                        custom_height_allowed=custom_allowed, grid=grid,
                        thickness_guidance=thickness)
    return ProfileLoadResult(built_in, effective, original, tuple(diagnostics))


def load_authoring_profile(path: str | Path | None = None) -> ProfileLoadResult:
    """Always return a usable effective profile, even for malformed user JSON."""
    if path is None:
        return apply_authoring_override(None)
    source = Path(path)
    try:
        raw = source.read_text(encoding="utf-8")
        if not raw.strip():
            raise ValueError("empty file")
        value = json.loads(raw, parse_constant=lambda token: (_ for _ in ()).throw(
            ValueError(f"non-finite JSON constant {token}")))
        if not isinstance(value, Mapping):
            raise ValueError("profile root must be an object")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        built_in = BUILT_IN_DOOM3_AUTHORING_PROFILE
        diagnostic = _diagnostic("PROFILE_PARSE_FAILED", "$", str(exc), True, None,
                                 built_in.id, DiagnosticSeverity.ERROR)
        return ProfileLoadResult(built_in, built_in, None, (diagnostic,))
    return apply_authoring_override(value)
