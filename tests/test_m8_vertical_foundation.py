from math import inf, nan
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.extrusion import ExtrusionDefinition
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.vertical import VerticalParameters
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def room(name="room", base_z=0, clear_height=160, **kwargs):
    return Room(name, 0, 0, base_z, 256, 256, clear_height, **kwargs)


def z_bounds(brush):
    return brush.planes[0].d, -brush.planes[1].d


def test_vertical_parameters_derive_clear_and_structural_planes():
    vertical = VerticalParameters(192, 160, 16, 8, 12)
    assert vertical.floor_clear_z == 192
    assert vertical.ceiling_clear_z == 352
    assert vertical.structural_bottom_z == 176
    assert vertical.structural_top_z == 360


@pytest.mark.parametrize("value", [nan, inf, -inf])
@pytest.mark.parametrize("field", [
    "base_z", "clear_height", "floor_thickness",
    "ceiling_thickness", "wall_thickness",
])
def test_vertical_parameters_reject_non_finite_values(field, value):
    values = dict(base_z=0, clear_height=160, floor_thickness=16,
                  ceiling_thickness=16, wall_thickness=16)
    values[field] = value
    with pytest.raises(ValueError, match=f"{field} must be finite"):
        VerticalParameters(**values)


@pytest.mark.parametrize("clear_height", [0, -1])
def test_vertical_parameters_reject_non_positive_clear_height(clear_height):
    with pytest.raises(ValueError, match="clear_height must be greater than zero"):
        VerticalParameters(0, clear_height)


@pytest.mark.parametrize("field", [
    "floor_thickness", "ceiling_thickness", "wall_thickness",
])
def test_vertical_parameters_reject_non_positive_thickness(field):
    values = dict(base_z=0, clear_height=160, floor_thickness=16,
                  ceiling_thickness=16, wall_thickness=16)
    values[field] = 0
    with pytest.raises(ValueError, match=f"{field} must be greater than zero"):
        VerticalParameters(**values)


def test_custom_height_and_unsnapped_base_are_preserved():
    vertical = VerticalParameters(150, 176)
    assert vertical.base_z == 150
    assert vertical.clear_height == 176
    assert vertical.ceiling_clear_z == 326


def test_negative_base_z_is_supported():
    assert VerticalParameters(-64, 160).ceiling_clear_z == 96


def test_room_exposes_backward_compatible_and_semantic_names():
    item = room(base_z=32, clear_height=176)
    assert item.z == item.base_z == 32
    assert item.height == item.clear_height == 176


def test_room_floor_ceiling_and_walls_use_local_vertical_planes():
    item = room(base_z=192, clear_height=160,
                floor_thickness=8, ceiling_thickness=12)
    shell = item.generate_shell()
    assert z_bounds(shell.floor_brushes[0]) == (184, 192)
    assert z_bounds(shell.ceiling_brushes[0]) == (352, 364)
    assert all(z_bounds(wall) == (192, 352) for wall in shell.wall_brushes)


def test_rooms_with_independent_heights_coexist():
    first = room("a", clear_height=160)
    second = Room("b", 512, 0, 0, 256, 256, 256)
    level = Level("m8", rooms=[first, second])
    shells = [item.generate_shell(level) for item in level.rooms]
    assert z_bounds(shells[0].ceiling_brushes[0])[0] == 160
    assert z_bounds(shells[1].ceiling_brushes[0])[0] == 256


def test_corridor_height_is_independent_from_rooms():
    first = room("a", clear_height=160)
    passage = Corridor("corridor", 256, 96, 0, 64, 256, 192,
                       orientation="x")
    second = Room("b", 512, 0, 0, 256, 256, 256)
    assert [obj.vertical_parameters().ceiling_clear_z
            for obj in (first, passage, second)] == [160, 192, 256]
    assert len(Level("m8", rooms=[first, second], corridors=[passage]).generate_brushes()) == 16


def test_extrusion_definition_validates_m8_semantics():
    assert ExtrusionDefinition(0, 176).clear_height == 176
    with pytest.raises(ValueError, match="clear_height must be greater than zero"):
        ExtrusionDefinition(0, 0)


def test_vertical_map_export_remains_standard_and_deterministic(tmp_path):
    project = Project("m8", levels=[Level("m8", rooms=[
        room("a", clear_height=160),
        Room("b", 512, 0, 192, 256, 256, 160),
    ])])
    first = Doom3MapExporter().export_project(project, tmp_path / "a.map").read_bytes()
    second = Doom3MapExporter().export_project(project, tmp_path / "b.map").read_bytes()
    assert first == second
    assert first.splitlines()[0] == b"Version 2"
    assert b"Deck" not in first and b"VerticalParameters" not in first
