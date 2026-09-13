from math import inf, nan
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.height_profile import (
    BuiltInHeight, CustomHeight, DOOM3_HEIGHT_PROFILES, HeightProfile,
    get_height_profile, resolve_height,
)
from dmd.core.level import Level
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def z_bounds(brush):
    return brush.planes[0].d, -brush.planes[1].d


def test_registry_contains_exact_neutral_doom3_guidance():
    assert list(DOOM3_HEIGHT_PROFILES) == [
        "doom3_128", "doom3_144", "doom3_160", "doom3_192", "doom3_256",
    ]
    assert [profile.clear_height for profile in DOOM3_HEIGHT_PROFILES.values()] == [
        128, 144, 160, 192, 256,
    ]


@pytest.mark.parametrize("profile_id, expected", [
    ("doom3_128", 128), ("doom3_144", 144), ("doom3_160", 160),
    ("doom3_192", 192), ("doom3_256", 256),
])
def test_builtin_profile_resolution(profile_id, expected):
    assert resolve_height(profile_id) == expected
    assert resolve_height(BuiltInHeight(profile_id)) == expected
    assert resolve_height(get_height_profile(profile_id)) == expected


@pytest.mark.parametrize("value", [176, 208, 224, 320])
def test_custom_height_resolution(value):
    assert resolve_height(CustomHeight(value)) == value


@pytest.mark.parametrize("value", [0, -1])
def test_non_positive_custom_height_is_rejected(value):
    with pytest.raises(ValueError, match="greater than zero"):
        CustomHeight(value)


@pytest.mark.parametrize("value", [nan, inf, -inf])
def test_non_finite_custom_height_is_rejected(value):
    with pytest.raises(ValueError, match="must be finite"):
        CustomHeight(value)


@pytest.mark.parametrize("value", [None, True, "176"])
def test_non_numeric_custom_height_is_rejected(value):
    with pytest.raises(TypeError, match="must be numeric"):
        CustomHeight(value)


def test_unknown_profile_is_rejected_without_fallback():
    with pytest.raises(ValueError, match="Unknown Height Profile"):
        resolve_height("doom3_standard")


def test_profile_identity_contains_no_absolute_z():
    profile = get_height_profile("doom3_160")
    assert profile == HeightProfile("doom3_160", 160)
    assert not hasattr(profile, "base_z")
    assert not hasattr(profile, "ceiling_z")


def test_explicit_reusable_profile_identity_is_retained_by_instance():
    profile = HeightProfile("project_mezzanine", 208)
    room = Room("profile", 0, 0, 0, 128, 128, profile)
    assert room.height == 208
    assert room.height_selection is profile


def test_same_profile_resolves_at_multiple_room_base_z_positions():
    lower = Room("lower", 0, 0, 0, 128, 128, BuiltInHeight("doom3_160"))
    upper = Room("upper", 256, 0, 256, 128, 128, BuiltInHeight("doom3_160"))
    assert lower.vertical_parameters().ceiling_clear_z == 160
    assert upper.vertical_parameters().ceiling_clear_z == 416
    assert lower.height_selection == upper.height_selection == BuiltInHeight("doom3_160")


def test_profile_room_geometry_uses_resolved_clear_height():
    room = Room("profile", 0, 0, 32, 128, 128, "doom3_192",
                floor_thickness=8, ceiling_thickness=24)
    shell = room.generate_shell()
    assert room.height == room.clear_height == 192
    assert z_bounds(shell.floor_brushes[0]) == (24, 32)
    assert z_bounds(shell.ceiling_brushes[0]) == (224, 248)
    assert all(z_bounds(wall) == (32, 224) for wall in shell.wall_brushes)


def test_custom_room_height_preserves_clear_height_semantics():
    room = Room("custom", 0, 0, 0, 128, 128, CustomHeight(176))
    assert room.height_selection == CustomHeight(176)
    assert room.vertical_parameters().ceiling_clear_z == 176


def test_rooms_and_corridor_own_independent_height_selections():
    room_a = Room("a", 0, 0, 0, 128, 128, "doom3_128")
    corridor = Corridor("c", 128, 32, 0, 64, 128, "doom3_144", orientation="x")
    room_b = Room("b", 256, 0, 0, 128, 128, CustomHeight(176))
    level = Level("mixed", rooms=[room_a, room_b], corridors=[corridor])
    assert [obj.clear_height for obj in (room_a, corridor, room_b)] == [128, 144, 176]
    assert len(level.generate_brushes()) == 16


def test_legacy_numeric_height_keeps_existing_behavior_and_no_profile_identity():
    room = Room("legacy", 0, 0, 16, 128, 128, 256)
    assert room.height == 256
    assert room.height_selection is None
    assert room.vertical_parameters().ceiling_clear_z == 272


def test_registry_is_immutable():
    with pytest.raises(TypeError):
        DOOM3_HEIGHT_PROFILES["doom3_176"] = HeightProfile("doom3_176", 176)
