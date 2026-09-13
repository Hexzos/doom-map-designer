from dataclasses import replace
from pathlib import Path
import math
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.straight_staircase import StaircaseError, StraightStaircase
from dmd.core.vertical_connector import (
    ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorRegistry,
    VerticalConnectorType,
)
from dmd.diagnostics.bsp_isolation import _brush_vertices, _is_degenerate
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def stair(vertical=128, rise=16, run=24, width=128, direction=(1, 0), downward=False,
          source_deck="main", target_deck="main"):
    count = vertical / rise if rise else 1
    distance = count * run
    low = ConnectorAnchor(0, 0, 0, source_deck)
    high = ConnectorAnchor(direction[0] * distance, direction[1] * distance,
                           vertical, target_deck)
    source, target = (high, low) if downward else (low, high)
    connector = VerticalConnector("stairs", "Stairs", VerticalConnectorType.STAIRCASE, (
        ConnectorStop("source", source), ConnectorStop("target", target),
    ))
    return StraightStaircase(connector, width, rise, run)


@pytest.mark.parametrize("field, value, code", [
    ("width", 0, "STAIR_INVALID_WIDTH"), ("width", -1, "STAIR_INVALID_WIDTH"),
    ("rise", 0, "STAIR_INVALID_RISE"), ("rise", -1, "STAIR_INVALID_RISE"),
    ("run", 0, "STAIR_INVALID_RUN"), ("run", -1, "STAIR_INVALID_RUN"),
    ("width", math.nan, "STAIR_INVALID_WIDTH"),
    ("rise", math.inf, "STAIR_INVALID_RISE"),
    ("run", -math.inf, "STAIR_INVALID_RUN"),
])
def test_parameter_validation(field, value, code):
    values = {"width": 128, "rise": 16, "run": 24}; values[field] = value
    with pytest.raises(StaircaseError) as error:
        StraightStaircase(stair().connector, **values)
    assert error.value.code == code


@pytest.mark.parametrize("vertical, rise, expected", [(128, 16, 8), (192, 16, 12), (120, 12, 10)])
def test_exact_step_count_is_number_of_vertical_increments(vertical, rise, expected):
    assert stair(vertical, rise).step_count == expected


def test_nondivisible_rise_rejects_without_adjustment():
    with pytest.raises(StaircaseError) as error:
        stair(190, 16)
    assert error.value.code == "STAIR_RISE_DOES_NOT_DIVIDE_VERTICAL_DISTANCE"


def test_zero_vertical_and_horizontal_direction_errors_are_distinct():
    with pytest.raises(StaircaseError) as error:
        stair(0, 16)
    assert error.value.code == "STAIR_ZERO_VERTICAL_DELTA"
    connector = VerticalConnector("s", "S", VerticalConnectorType.STAIRCASE, (
        ConnectorStop("a", ConnectorAnchor(0, 0, 0, "main")),
        ConnectorStop("b", ConnectorAnchor(0, 0, 128, "main")),
    ))
    with pytest.raises(StaircaseError) as error:
        StraightStaircase(connector, 128, 16, 24)
    assert error.value.code == "STAIR_ZERO_HORIZONTAL_DIRECTION"


def test_horizontal_fit_is_exact_and_mismatch_rejected():
    item = stair()
    assert item.required_horizontal_run == 8 * 24
    moved = item.connector.with_replaced_anchor(
        "target", ConnectorAnchor(191, 0, 128, "main"))
    with pytest.raises(StaircaseError) as error:
        replace(item, connector=moved)
    assert error.value.code == "STAIR_HORIZONTAL_RUN_MISMATCH"


@pytest.mark.parametrize("direction", [(1, 0), (0, 1), (2**-.5, 2**-.5)])
def test_cardinal_and_diagonal_generation_uses_perpendicular_width(direction):
    item = stair(direction=direction, width=96)
    vertices = [point for brush in item.generate_brushes() for point in _brush_vertices(brush)]
    right = (-item.physical_forward[1], item.physical_forward[0])
    lateral = [x * right[0] + y * right[1] for x, y, _ in vertices]
    assert max(lateral) - min(lateral) == pytest.approx(96)


def test_generated_brushes_are_convex_nondegenerate_and_reach_exact_target():
    item = stair()
    brushes = item.generate_brushes()
    assert len(brushes) == item.step_count == 8
    assert not any(_is_degenerate(brush) for brush in brushes)
    tops = sorted({max(point[2] for point in _brush_vertices(brush)) for brush in brushes})
    assert tops == list(range(16, 129, 16))
    assert max(tops) == item.connector.target_anchor.z


def test_each_step_has_requested_run_and_uniform_floating_thickness():
    item = stair(run=20)
    for brush in item.generate_brushes():
        vertices = _brush_vertices(brush)
        xs = [point[0] for point in vertices]
        assert max(xs) - min(xs) == pytest.approx(20)
        zs = [point[2] for point in vertices]
        assert max(zs) - min(zs) == pytest.approx(item.tread_thickness)


def test_downward_semantics_normalize_physical_generation():
    item = stair(downward=True)
    assert item.connector.signed_vertical_delta == -128
    assert max(point[2] for brush in item.generate_brushes()
               for point in _brush_vertices(brush)) == 128


def test_same_and_cross_deck_require_no_stack_or_overlap():
    same = stair()
    cross = stair(source_deck="main", target_deck="upper")
    scene = Level("test", decks=[DeckRegion("main", "Main"), DeckRegion("upper", "Upper")])
    registry = VerticalConnectorRegistry(scene)
    registry.add(same.connector); registry.add(replace(cross.connector, id="cross"))
    assert len(registry.list()) == 2


def test_grid_analysis_and_fine_precision_warning():
    aligned = stair(run=16, width=128)
    assert not aligned.aligned_to_16 and aligned.aligned_to_8
    fine = stair(vertical=16, rise=4, run=3, width=64)
    assert not fine.aligned_to_8
    assert fine.warnings == ("STAIR_FINE_PRECISION",)


def test_parametric_regeneration_preserves_connector_identity():
    original = stair(width=64)
    regenerated = replace(original, width=128)
    assert regenerated.id == original.id
    assert regenerated.generate_brushes() != original.generate_brushes()


def test_project_geometry_generator_exports_deterministically(tmp_path):
    room = Room("sealed", -512, -512, 0, 256, 256, 160)
    project = Project("stairs", rooms=[room], geometry_generators=[stair()])
    first, second = tmp_path / "a.map", tmp_path / "b.map"
    Doom3MapExporter().export_project(project, first)
    Doom3MapExporter().export_project(project, second)
    assert first.read_bytes() == second.read_bytes()
    assert first.read_text().count("brushDef3") == 14
