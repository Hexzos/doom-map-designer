"""Production authoring profiles for object-local clear interior height."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from numbers import Real
from types import MappingProxyType
from typing import Mapping, TypeAlias


def _validate_clear_height(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError("clear_height must be numeric")
    resolved = float(value)
    if not isfinite(resolved):
        raise ValueError("clear_height must be finite")
    if resolved <= 0:
        raise ValueError("clear_height must be greater than zero")
    return resolved


@dataclass(frozen=True)
class HeightProfile:
    """Reusable DMD authoring guidance; never an absolute Z position."""

    id: str
    clear_height: float

    def __post_init__(self) -> None:
        if not self.id or not self.id.strip():
            raise ValueError("Height Profile id must not be empty")
        object.__setattr__(self, "clear_height", _validate_clear_height(self.clear_height))


@dataclass(frozen=True)
class BuiltInHeight:
    profile_id: str

    def __post_init__(self) -> None:
        if not self.profile_id or not self.profile_id.strip():
            raise ValueError("profile_id must not be empty")


@dataclass(frozen=True)
class CustomHeight:
    clear_height: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "clear_height", _validate_clear_height(self.clear_height))


HeightSelection: TypeAlias = HeightProfile | BuiltInHeight | CustomHeight
HeightInput: TypeAlias = Real | str | HeightProfile | HeightSelection


_BUILT_IN_HEIGHT_PROFILES = {
    f"doom3_{height}": HeightProfile(f"doom3_{height}", height)
    for height in (128, 144, 160, 192, 256)
}

# Immutable registry: these are DMD built-in Doom 3 measured-height guidance,
# not engine requirements, gameplay requirements, or universal standards.
DOOM3_HEIGHT_PROFILES: Mapping[str, HeightProfile] = MappingProxyType(
    _BUILT_IN_HEIGHT_PROFILES
)


def get_height_profile(profile_id: str) -> HeightProfile:
    try:
        return DOOM3_HEIGHT_PROFILES[profile_id]
    except KeyError as exc:
        raise ValueError(f"Unknown Height Profile: {profile_id}") from exc


def resolve_height(selection: HeightInput) -> float:
    """Resolve built-in/custom/numeric selection to deterministic clear height."""
    if isinstance(selection, HeightProfile):
        return selection.clear_height
    if isinstance(selection, BuiltInHeight):
        return get_height_profile(selection.profile_id).clear_height
    if isinstance(selection, CustomHeight):
        return selection.clear_height
    if isinstance(selection, str):
        return get_height_profile(selection).clear_height
    return _validate_clear_height(selection)


def selection_for(value: HeightInput) -> HeightSelection | None:
    """Return serializable authoring identity when one was explicitly selected."""
    if isinstance(value, HeightProfile | BuiltInHeight | CustomHeight):
        return value
    if isinstance(value, str):
        get_height_profile(value)
        return BuiltInHeight(value)
    return None
