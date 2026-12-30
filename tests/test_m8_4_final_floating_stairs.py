from pathlib import Path
import math
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.composite_staircase import CompositeStairShape, CompositeStaircase, StairTurn
from dmd.core.connector_validation import brush_bounds, connector_bounds
from dmd.core.straight_staircase import StaircaseError, StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType


def straight(*, downward=False, thickness=8, origin=(0, 0)):
    x, y = origin
    low, high = ConnectorAnchor(x, y, 0, "lower"), ConnectorAnchor(x+192, y, 128, "upper")
    source, target = (high, low) if downward else (low, high)
    base = VerticalConnector("straight", "Straight", VerticalConnectorType.STAIRCASE,
                             (ConnectorStop("source", source), ConnectorStop("target", target)))
    return StraightStaircase(base, 64, 16, 24, tread_thickness=thickness)


def composite(shape=CompositeStairShape.L_SHAPED, *, downward=False, thickness=8):
    low = ConnectorAnchor(0, 0, 0, "lower")
    target_xy = (144, 208) if shape is CompositeStairShape.L_SHAPED else (0, 88)
    high = ConnectorAnchor(*target_xy, 192, "upper")
    source, target = (high, low) if downward else (low, high)
    base = VerticalConnector("composite", "Composite", VerticalConnectorType.STAIRCASE,
                             (ConnectorStop("source", source), ConnectorStop("target", target)))
    return CompositeStaircase(base, shape, 64, 16, 24, 64, (1, 0), StairTurn.RIGHT,
                              6, 24 if shape is CompositeStairShape.U_SHAPED else 16,
                              tread_thickness=thickness)


def test_uniform_custom_thickness_rise_run_width_and_target_top():
    item = straight(thickness=6)
    bounds = [brush_bounds(brush) for brush in item.generate_brushes()]
    assert all(bound.max_z-bound.min_z == pytest.approx(6) for bound in bounds)
    assert [b.max_z for b in bounds] == list(range(16, 129, 16))
    assert all(b.max_x-b.min_x == pytest.approx(24) for b in bounds)
    assert all(b.max_y-b.min_y == pytest.approx(64) for b in bounds)
    assert bounds[-1].max_z == item.connector.target_anchor.z


def test_later_steps_are_not_columns_and_underside_is_open():
    item = straight()
    bounds = [brush_bounds(brush) for brush in item.generate_brushes()]
    assert {round(b.max_z-b.min_z, 6) for b in bounds} == {8}
    assert bounds[-1].min_z == 120
    # A point below the final tread footprint is not occupied by stair mass.
    x, y, z = 180, 0, 64
    assert not any(b.min_x <= x <= b.max_x and b.min_y <= y <= b.max_y and b.min_z <= z <= b.max_z
                   for b in bounds)


@pytest.mark.parametrize("shape", [CompositeStairShape.L_SHAPED, CompositeStairShape.U_SHAPED])
def test_composite_flights_float_and_landing_alignment(shape):
    item = composite(shape)
    flight_bounds = [[brush_bounds(brush) for brush in flight.generate_brushes()] for flight in item.flights]
    landing = brush_bounds(item.landing.generate_brushes()[0])
    assert all(bound.max_z-bound.min_z == 8 for flight in flight_bounds for bound in flight)
    assert landing.max_z-landing.min_z == 8
    assert flight_bounds[0][-1].max_z == landing.max_z == item.landing_elevation
    assert flight_bounds[1][0].max_z - landing.max_z == item.rise
    assert flight_bounds[1][-1].max_z == max(stop.anchor.z for stop in item.connector.stops)


def test_reverse_direction_produces_same_physical_floating_geometry():
    assert straight().generate_brushes() == straight(downward=True).generate_brushes()
    assert composite().generate_brushes() == composite(downward=True).generate_brushes()


def test_stair_occupancy_remains_full_semantic_path():
    for item in (straight(), composite()):
        physical_min = min(brush_bounds(brush).min_z for brush in item.generate_brushes())
        _, occupancy = connector_bounds(item)
        assert occupancy.min_z == 0 and occupancy.max_z == max(s.anchor.z for s in item.connector.stops)
        assert physical_min > occupancy.min_z


@pytest.mark.parametrize("value", [0, -1, math.nan, math.inf])
def test_invalid_tread_thickness_rejected(value):
    with pytest.raises(StaircaseError, match="STAIR_INVALID_TREAD_THICKNESS"):
        straight(thickness=value)
