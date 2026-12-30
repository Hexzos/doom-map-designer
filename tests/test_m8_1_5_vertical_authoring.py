from pathlib import Path
import importlib.util
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.authoring_profile import (
    BUILT_IN_DOOM3_AUTHORING_PROFILE,
    apply_authoring_override,
    selection_from_guidance,
)
from dmd.core.config import DEFAULT_GRID_SIZE
from dmd.core.height_profile import BuiltInHeight, CustomHeight, DOOM3_HEIGHT_PROFILES
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def load_demo():
    path = ROOT / "tests"/"support"/"generate_vertical_authoring.py"
    spec = importlib.util.spec_from_file_location("m8_1_5_demo", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_builtin_profile_file_matches_runtime_authorities():
    document = json.loads((ROOT / "profiles" / "doom3_authoring.json").read_text())
    profile = BUILT_IN_DOOM3_AUTHORING_PROFILE
    assert document["schema_version"] == profile.schema_version
    assert document["profile_version"] == profile.profile_version
    assert document["vertical"]["height_guidance"] == [
        value.clear_height for value in DOOM3_HEIGHT_PROFILES.values()
    ]
    assert document["grid"]["primary_structural"] == DEFAULT_GRID_SIZE


@pytest.mark.parametrize("height", [128, 144, 160, 192, 256])
def test_guidance_bridge_preserves_builtin_identity_and_geometry(height):
    profile = BUILT_IN_DOOM3_AUTHORING_PROFILE
    selection = selection_from_guidance(profile, height)
    room = Room("guided", 0, 0, 32, 128, 128, selection)
    assert selection == BuiltInHeight(f"doom3_{height}")
    assert room.height_selection is selection
    assert room.vertical_parameters().ceiling_clear_z == 32 + height


def test_override_added_guidance_becomes_explicit_custom_selection():
    profile = apply_authoring_override(
        {"vertical": {"height_guidance": [128, 176, 256]}}
    ).effective
    selection = selection_from_guidance(profile, 176)
    assert selection == CustomHeight(176)
    assert Room("custom", 0, 0, 0, 128, 128, selection).clear_height == 176


def test_selection_rejects_values_outside_effective_guidance():
    with pytest.raises(ValueError, match="effective height guidance"):
        selection_from_guidance(BUILT_IN_DOOM3_AUTHORING_PROFILE, 176)


def test_invalid_grid_override_falls_back_without_geometry_snapping():
    result = apply_authoring_override({"grid": {"primary_structural": -16}})
    assert result.effective.grid.primary_structural == DEFAULT_GRID_SIZE
    assert any(item.fallback_applied for item in result.diagnostics)
    room = Room("fractional", 3.5, 7.25, 11.5, 101.25, 99.5, 160)
    assert (room.x, room.y, room.z, room.width, room.depth) == (
        3.5, 7.25, 11.5, 101.25, 99.5,
    )


def test_local_base_z_and_thickness_are_independent_of_profile_and_grid():
    selection = BuiltInHeight("doom3_160")
    low = Room("low", 0, 0, 0, 128, 128, selection, wall_thickness=8)
    high = Room("high", 256, 0, 256, 128, 128, selection, wall_thickness=32)
    assert (low.clear_height, high.clear_height) == (160, 160)
    assert (low.vertical_parameters().ceiling_clear_z,
            high.vertical_parameters().ceiling_clear_z) == (160, 416)
    assert (low.wall_thickness, high.wall_thickness) == (8, 32)


def test_legacy_numeric_height_remains_supported():
    room = Room("legacy", 0, 0, 24, 128, 128, 176)
    assert room.height_selection is None
    assert room.vertical_parameters().ceiling_clear_z == 200


def test_final_demo_integrates_profiles_override_fallback_and_hybrid_curve():
    demo = load_demo()
    project, resolution = demo.build_project()
    rooms = project.levels[0].rooms
    by_name = {room.name: room for room in rooms}
    assert resolution.effective.grid.primary_structural == DEFAULT_GRID_SIZE
    assert resolution.effective.grid.complex_structural == 8
    assert any(item.path == "grid.fine_precision_threshold" and item.fallback_applied
               for item in resolution.diagnostics)
    assert by_name["override_custom_176"].height_selection == CustomHeight(176)
    assert by_name["guidance_160_low"].clear_height == 160
    assert by_name["guidance_160_elevated"].vertical_parameters().ceiling_clear_z == 416
    curved = by_name["profile_curve_192"]
    assert curved.is_parametric and curved.clear_height == 192
    assert project.patches
    patch_z = [{point.z for row in patch.control_points for point in row}
               for patch in project.patches]
    assert all(min(values) == 0 and max(values) == 192 for values in patch_z)
    assert curved.generate_shell().wall_brushes


def test_final_demo_exports_a_structural_and_patch_map(tmp_path):
    project, _ = load_demo().build_project()
    output = tmp_path / "m8_1_5.map"
    Doom3MapExporter().export_project(project, output)
    text = output.read_text()
    assert text.startswith("Version 2")
    assert "patchDef2" in text
    assert "brushDef3" in text
