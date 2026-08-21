from pathlib import Path
import math
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.lift import LiftClearance, LiftConnector, LiftError, LiftPlatform, LiftShaft
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType


def make_lift(zs=(0, 192), order=None, *, shaft=None, platform=None, clearance=None, preview="s0", decks=None):
    order = order or range(len(zs)); decks = decks or ["main"] * len(zs)
    stops = tuple(ConnectorStop(f"s{i}", ConnectorAnchor(0, 0, zs[i], decks[i])) for i in order)
    connector = VerticalConnector("lift", "Lift", VerticalConnectorType.LIFT, stops)
    return LiftConnector(connector, shaft or LiftShaft(0, 0, 128, 128, -32, max(zs)+32, 8),
                         platform or LiftPlatform(96, 96, 8), clearance or LiftClearance.symmetric(8), preview)


@pytest.mark.parametrize("field,value,code", [
    ("inner_width", 0, "LIFT_INVALID_SHAFT_WIDTH"), ("inner_width", -1, "LIFT_INVALID_SHAFT_WIDTH"),
    ("inner_depth", math.nan, "LIFT_INVALID_SHAFT_DEPTH"), ("inner_depth", math.inf, "LIFT_INVALID_SHAFT_DEPTH"),
])
def test_invalid_shaft_dimensions(field, value, code):
    args = dict(center_x=0, center_y=0, inner_width=128, inner_depth=128, bottom_z=-32, top_z=224, wall_thickness=8)
    args[field] = value
    with pytest.raises(LiftError, match=code): LiftShaft(**args)


@pytest.mark.parametrize("field,value,code", [
    ("width", 0, "LIFT_INVALID_PLATFORM_WIDTH"), ("depth", -1, "LIFT_INVALID_PLATFORM_DEPTH"),
    ("thickness", math.nan, "LIFT_INVALID_PLATFORM_THICKNESS"),
])
def test_invalid_platform_dimensions(field, value, code):
    args = dict(width=96, depth=96, thickness=8); args[field] = value
    with pytest.raises(LiftError, match=code): LiftPlatform(**args)


def test_clearance_zero_exact_fit_and_negative():
    lift = make_lift(platform=LiftPlatform(128, 128, 8), clearance=LiftClearance.symmetric(0))
    assert "LIFT_ZERO_CLEARANCE" in lift.warnings
    with pytest.raises(LiftError, match="LIFT_INVALID_CLEARANCE"): LiftClearance(-1, 0, 0, 0)


def test_platform_and_clearance_cannot_exceed_shaft():
    make_lift(platform=LiftPlatform(112, 112, 8), clearance=LiftClearance.symmetric(8))
    with pytest.raises(LiftError, match="LIFT_PLATFORM_EXCEEDS_SHAFT"):
        make_lift(platform=LiftPlatform(113, 112, 8), clearance=LiftClearance.symmetric(8))


@pytest.mark.parametrize("count", [2, 3, 5])
def test_unbounded_multi_stop(count):
    lift = make_lift(tuple(i * 64 for i in range(count)))
    assert len(lift.stops) == count


def test_authoring_order_physical_order_and_derived_travel():
    lift = make_lift((0, 192, 384), order=(2, 0, 1))
    assert [s.anchor.z for s in lift.stops] == [384, 0, 192]
    assert [s.anchor.z for s in lift.physical_stops] == [0, 192, 384]
    assert lift.travel_span == 384 and lift.travel_vector == (0.0, 0.0, 384)


def test_preview_top_bottom_and_only_platform_moves():
    low = make_lift((0, 192), preview="s0")
    high = make_lift((0, 192), preview="s1")
    assert (low.platform_top_z, low.platform_bottom_z) == (0, -8)
    assert (high.platform_top_z, high.platform_bottom_z) == (192, 184)
    assert low.generate_shaft_brushes() == high.generate_shaft_brushes()
    assert low.generate_platform_brushes() != high.generate_platform_brushes()


def test_same_and_cross_deck_are_valid_without_stack():
    assert len(make_lift((0, 192), decks=["main", "main"]).stops) == 2
    assert len(make_lift((0, 192, 384), decks=["a", "b", "c"]).stops) == 3


def test_duplicate_outside_and_preview_diagnostics():
    with pytest.raises(LiftError, match="LIFT_DUPLICATE_STOP_ELEVATION"): make_lift((0, 0))
    with pytest.raises(LiftError, match="LIFT_STOP_OUTSIDE_SHAFT"):
        make_lift(shaft=LiftShaft(0, 0, 128, 128, 0, 224, 8))
    with pytest.raises(LiftError, match="LIFT_INVALID_PREVIEW_STOP"): make_lift(preview="missing")


def test_convex_controlled_shell_counts_and_geometry_order_independence():
    a = make_lift((0, 192, 384), order=(0, 1, 2))
    b = make_lift((0, 192, 384), order=(2, 0, 1))
    assert len(a.generate_shaft_brushes()) == 4
    assert len(a.generate_platform_brushes()) == 1
    assert a.generate_shaft_brushes() == b.generate_shaft_brushes()
    assert all(len(brush.planes) == 6 for brush in a.generate_brushes())


def test_asymmetric_clearance_and_grid_analysis():
    lift = make_lift(clearance=LiftClearance(4, 12, 8, 8))
    assert lift.clearance.left != lift.clearance.right
    assert lift.aligned_to_8 is False and lift.aligned_to_16 is False
