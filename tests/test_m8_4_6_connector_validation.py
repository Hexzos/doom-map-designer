from pathlib import Path
import copy
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.composite_staircase import CompositeStairShape, CompositeStaircase, StairTurn
from dmd.core.connector_validation import (AnchorRelation, Bounds3D, SpatialObjectBounds,
    ValidationSeverity, anchor_relation, brush_bounds, connector_bounds, validate_connectors)
from dmd.core.lift import LiftClearance, LiftConnector, LiftPlatform, LiftShaft
from dmd.core.moving_platform import MovingPlatform, MovingPlatformConnector
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType


def vc(identifier, kind, points, hosts=None, decks=None):
    hosts = hosts or [None] * len(points); decks = decks or ["main"] * len(points)
    stops = tuple(ConnectorStop(f"{identifier}_{i}", ConnectorAnchor(*point, decks[i], hosts[i]))
                  for i, point in enumerate(points))
    return VerticalConnector(identifier, identifier, kind, stops)


def straight(identifier="straight", origin=(0, 0), hosts=None):
    x, y = origin
    return StraightStaircase(vc(identifier, VerticalConnectorType.STAIRCASE,
                                ((x, y, 0), (x+288, y, 192)), hosts), 64, 16, 24)


def composite(identifier="composite", origin=(512, 0)):
    x, y = origin
    connector = vc(identifier, VerticalConnectorType.STAIRCASE, ((x, y, 0), (x+144, y+208, 192)))
    return CompositeStaircase(connector, CompositeStairShape.L_SHAPED, 64, 16, 24, 64,
                              (1, 0), StairTurn.RIGHT, 6, 16)


def lift(identifier="lift", center=(1024, 0), hosts=None):
    x, y = center
    connector = vc(identifier, VerticalConnectorType.LIFT, ((x, y, 0), (x, y, 192)), hosts)
    return LiftConnector(connector, LiftShaft(x, y, 128, 128, -32, 224, 8),
                         LiftPlatform(96, 96, 8), LiftClearance.symmetric(8), f"{identifier}_0")


def moving(identifier="moving", center=(1536, 0), hosts=None):
    x, y = center
    connector = vc(identifier, VerticalConnectorType.MOVING_PLATFORM, ((x, y, 0), (x, y, 192)), hosts)
    return MovingPlatformConnector(connector, MovingPlatform(96, 64, 8), f"{identifier}_0")


def test_anchor_bound_classification():
    bounds = Bounds3D(0, 10, 0, 10, 0, 10)
    assert anchor_relation(ConnectorAnchor(5, 5, 5, "main"), bounds) is AnchorRelation.INSIDE
    assert anchor_relation(ConnectorAnchor(0, 5, 5, "main"), bounds) is AnchorRelation.ON_BOUNDARY
    assert anchor_relation(ConnectorAnchor(10.5, 5, 5, "main"), bounds) is AnchorRelation.NEAR_BOUNDARY
    assert anchor_relation(ConnectorAnchor(12, 5, 5, "main"), bounds) is AnchorRelation.OUTSIDE


def test_host_exists_inside_and_boundary_are_valid():
    item = straight(hosts=["source", "target"])
    hosts = (SpatialObjectBounds("source", "main", Bounds3D(-32, 0, -32, 32, -16, 16)),
             SpatialObjectBounds("target", "main", Bounds3D(288, 320, -32, 32, 176, 208)))
    result = validate_connectors((item,), hosts=hosts).results[0]
    assert result.host_valid and any("ON_BOUNDARY" in d.code for d in result.diagnostics)


def test_missing_host_deck_mismatch_and_outside_are_structured():
    item = moving(hosts=["missing", "wrong"])
    hosts = (SpatialObjectBounds("wrong", "upper", Bounds3D(2000, 2100, 0, 100, 0, 300)),)
    result = validate_connectors((item,), hosts=hosts).results[0]
    codes = {item.code for item in result.diagnostics}
    assert {"CONNECTOR_HOST_NOT_FOUND", "CONNECTOR_HOST_DECK_MISMATCH", "CONNECTOR_ANCHOR_OUTSIDE_HOST"} <= codes
    assert not result.host_valid


def test_straight_occupancy_contains_every_step_brush():
    item = straight(); structural, reserved = connector_bounds(item)
    assert structural == reserved
    assert all(structural.contains(brush_bounds(brush)) for brush in item.generate_brushes())


def test_composite_occupancy_contains_flights_and_landing_for_l_and_u():
    l_stair = composite()
    u_connector = vc("u", VerticalConnectorType.STAIRCASE, ((0, 512, 0), (0, 600, 192)))
    u_stair = CompositeStaircase(u_connector, CompositeStairShape.U_SHAPED, 64, 16, 24, 64,
                                 (1, 0), StairTurn.RIGHT, 6, 24)
    for item in (l_stair, u_stair):
        occupied, _ = connector_bounds(item)
        assert all(occupied.contains(brush_bounds(brush)) for brush in item.generate_brushes())


def test_expected_host_contact_is_not_unrelated_conflict():
    item = straight(hosts=["source", "target"])
    structures = (SpatialObjectBounds("source", "main", Bounds3D(-32, 32, -32, 32, -16, 16)),
                  SpatialObjectBounds("target", "main", Bounds3D(256, 320, -32, 32, 176, 208)))
    result = validate_connectors((item,), hosts=structures, structures=structures).results[0]
    assert not any(d.code == "STAIR_OCCUPANCY_CONFLICT" for d in result.diagnostics)


def test_unrelated_stair_lift_and_platform_conflicts():
    obstacle = SpatialObjectBounds("obstacle", "main", Bounds3D(-100, 2000, -20, 20, -16, 200))
    results = validate_connectors((straight(), lift(), moving()), structures=(obstacle,)).results
    assert {next(d.code for d in result.diagnostics if d.object_id == "obstacle") for result in results} == {
        "STAIR_OCCUPANCY_CONFLICT", "LIFT_SHAFT_CONFLICT", "PLATFORM_SWEPT_VOLUME_CONFLICT"}


def test_lift_platform_travel_is_inside_clear_reserved_volume():
    item = lift(); _, clear = connector_bounds(item)
    for stop in item.stops:
        platform = brush_bounds(item.platform.brush_at(stop.anchor.x, stop.anchor.y, stop.anchor.z))
        assert clear.contains(platform)


def test_moving_platform_reuses_m8_4_5_swept_volume():
    item = moving(); _, reserved = connector_bounds(item); swept = item.swept_volume
    assert reserved == Bounds3D(swept.min_x, swept.max_x, swept.min_y, swept.max_y, swept.min_z, swept.max_z)


def test_cross_connector_conflicts_and_independent_connectors():
    conflict = validate_connectors((straight(), lift(center=(128, 0)), moving(center=(144, 0))))
    codes = {d.code for d in conflict.cross_connector_diagnostics}
    assert "CONNECTOR_RESERVED_SPACE_OVERLAP" in codes
    separated = validate_connectors((straight(), lift(), moving()))
    assert separated.cross_connector_diagnostics == ()


def test_two_lift_reserved_overlap_is_error():
    result = validate_connectors((lift("a", (0, 0)), lift("b", (32, 0))))
    diagnostic = result.cross_connector_diagnostics[0]
    assert diagnostic.code == "CONNECTOR_CONNECTOR_CONFLICT" and diagnostic.severity is ValidationSeverity.ERROR


def test_bounds_only_marker_and_valid_project_summary():
    result = validate_connectors((straight(), composite(), lift(), moving()))
    assert result.summary.connectors_checked == 4 and result.summary.errors == 0
    assert all(any(d.code == "VALIDATION_BOUNDS_ONLY" for d in item.diagnostics) for item in result.results)


def test_validation_is_deterministic_and_does_not_mutate():
    connectors = (moving(), straight(), lift())
    before = copy.deepcopy(connectors)
    first = validate_connectors(connectors); second = validate_connectors(reversed(connectors))
    assert first == second and connectors == before
    assert [item.connector_id for item in first.results] == sorted(item.id for item in connectors)
