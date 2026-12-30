import json
from math import inf, nan
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.authoring_profile import (
    BUILT_IN_DOOM3_AUTHORING_PROFILE, DiagnosticSeverity,
    apply_authoring_override, load_authoring_profile,
)
from dmd.core.height_profile import CustomHeight, resolve_height


def codes(result):
    return [item.code for item in result.diagnostics]


def test_default_profile_loads_without_diagnostics():
    result = load_authoring_profile()
    assert result.effective is BUILT_IN_DOOM3_AUTHORING_PROFILE
    assert result.diagnostics == ()


def test_production_json_matches_builtin_profile(tmp_path):
    source = ROOT / "profiles" / "doom3_authoring.json"
    result = load_authoring_profile(source)
    assert result.effective.height_guidance == (128, 144, 160, 192, 256)
    assert result.effective.grid.primary_structural == 16
    assert result.effective.grid.complex_structural == 8
    assert result.effective.thickness_guidance == (8, 16, 32)
    assert not [item for item in result.diagnostics if item.severity is DiagnosticSeverity.ERROR]


def test_valid_full_override_loads_and_normalizes_lists():
    result = apply_authoring_override({
        "vertical": {"height_guidance": [256, 128, 176], "custom_height_allowed": False},
        "grid": {"primary_structural": 32, "complex_structural": 8,
                 "adaptive_fallback": False, "fine_precision_threshold": 2},
        "thickness": {"guidance": [32, 8, 16]},
    })
    assert result.effective.height_guidance == (128, 176, 256)
    assert result.effective.custom_height_allowed is False
    assert result.effective.grid.primary_structural == 32
    assert result.effective.grid.adaptive_fallback is False
    assert result.effective.thickness_guidance == (8, 16, 32)


def test_partial_override_inherits_every_missing_property():
    result = apply_authoring_override({"vertical": {"height_guidance": [128, 160, 192]}})
    assert result.effective.height_guidance == (128, 160, 192)
    assert result.effective.grid == BUILT_IN_DOOM3_AUTHORING_PROFILE.grid
    assert result.effective.thickness_guidance == (8, 16, 32)


def test_mixed_profile_applies_property_level_fallback():
    result = apply_authoring_override({
        "grid": {"primary_structural": -16, "complex_structural": 8},
        "vertical": {"height_guidance": [128, 176, 256]},
    })
    assert result.effective.grid.primary_structural == 16
    assert result.effective.grid.complex_structural == 8
    assert result.effective.height_guidance == (128, 176, 256)
    diagnostic = next(item for item in result.diagnostics
                      if item.path == "grid.primary_structural")
    assert diagnostic.fallback_applied is True
    assert diagnostic.original_value == -16 and diagnostic.effective_value == 16


@pytest.mark.parametrize("value", [-16, 0, nan, inf, -inf, "16", True, 3])
def test_invalid_primary_grid_falls_back_independently(value):
    result = apply_authoring_override({"grid": {
        "primary_structural": value, "complex_structural": 32}})
    assert result.effective.grid.primary_structural == 16
    assert result.effective.grid.complex_structural == 32
    assert "PROFILE_INVALID_VALUE" in codes(result)


@pytest.mark.parametrize("value", [
    [-1, 128], [0, 128], [nan, 128], [inf, 128], ["176", 128],
    "128,160", [], None,
])
def test_invalid_height_guidance_falls_back(value):
    result = apply_authoring_override({"vertical": {"height_guidance": value}})
    assert result.effective.height_guidance == (128, 144, 160, 192, 256)
    assert "PROFILE_INVALID_VALUE" in codes(result)


@pytest.mark.parametrize("value", [[8, 0], [8, -16], [8, nan], "8,16"])
def test_invalid_thickness_guidance_falls_back(value):
    result = apply_authoring_override({"thickness": {"guidance": value}})
    assert result.effective.thickness_guidance == (8, 16, 32)


def test_duplicate_guidance_is_deterministically_normalized():
    result = apply_authoring_override({"vertical": {
        "height_guidance": [256, 128, 176, 128]}})
    assert result.effective.height_guidance == (128, 176, 256)
    assert "PROFILE_DUPLICATES_NORMALIZED" in codes(result)


def test_fine_grid_is_valid_with_warning_and_without_fallback():
    result = apply_authoring_override({"grid": {"complex_structural": 4}})
    assert result.effective.grid.complex_structural == 4
    diagnostic = next(item for item in result.diagnostics if item.code == "PROFILE_FINE_GRID")
    assert diagnostic.severity is DiagnosticSeverity.WARNING
    assert diagnostic.fallback_applied is False


@pytest.mark.parametrize("contents", ["{", "", "[]", '{"grid":{"primary_structural":NaN}}'])
def test_malformed_file_returns_usable_builtin(tmp_path, contents):
    path = tmp_path / "override.json"
    path.write_text(contents, encoding="utf-8")
    result = load_authoring_profile(path)
    assert result.effective is BUILT_IN_DOOM3_AUTHORING_PROFILE
    assert codes(result) == ["PROFILE_PARSE_FAILED"]


def test_unknown_fields_warn_and_are_not_reinterpreted():
    result = apply_authoring_override({"future_magic": 42,
        "grid": {"primary_structural": 32, "snap_everything": True}})
    assert result.effective.grid.primary_structural == 32
    assert [item.path for item in result.diagnostics
            if item.code == "PROFILE_UNKNOWN_FIELD"] == ["future_magic", "grid.snap_everything"]


def test_wrong_nested_type_falls_back_without_affecting_other_properties():
    result = apply_authoring_override({"grid": [],
        "vertical": {"height_guidance": [128, 176]}})
    assert result.effective.grid == BUILT_IN_DOOM3_AUTHORING_PROFILE.grid
    assert result.effective.height_guidance == (128, 176)


def test_defaults_and_caller_override_are_not_mutated_between_loads():
    override = {"vertical": {"height_guidance": [128, 176]}}
    original_json = json.dumps(override)
    first = apply_authoring_override(override)
    second = apply_authoring_override({"grid": {"primary_structural": 32}})
    assert json.dumps(override) == original_json
    assert BUILT_IN_DOOM3_AUTHORING_PROFILE.height_guidance == (128, 144, 160, 192, 256)
    assert second.effective.height_guidance == BUILT_IN_DOOM3_AUTHORING_PROFILE.height_guidance
    assert first.original_override is not override


def test_custom_object_height_does_not_need_to_appear_in_guidance():
    result = apply_authoring_override({"vertical": {"height_guidance": [128, 160, 192]}})
    assert 176 not in result.effective.height_guidance
    assert resolve_height(CustomHeight(176)) == 176
