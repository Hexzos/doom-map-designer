from pathlib import Path
import math
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.vertical_connector import (
    ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorRegistry,
    VerticalConnectorType, VerticalDirection,
)
from dmd.objects.room import Room


def connector(connector_id="c", source=None, target=None, kind=VerticalConnectorType.GENERIC):
    source = source or ConnectorAnchor(0, 0, 0, "a")
    target = target or ConnectorAnchor(3, 4, 12, "b")
    return VerticalConnector(connector_id, "Connector", kind, (
        ConnectorStop("source", source), ConnectorStop("target", target),
    ))


def level():
    return Level("test", decks=[DeckRegion("a", "A"), DeckRegion("b", "B")], rooms=[
        Room("room_a", 0, 0, 0, 128, 128, 128, deck_id="a"),
        Room("room_b", 0, 0, 256, 128, 128, 128, deck_id="b"),
    ])


def test_identity_name_and_every_reserved_type():
    assert connector().id == "c" and connector().name == "Connector"
    for kind in VerticalConnectorType:
        assert connector(kind=kind).connector_type is kind
    with pytest.raises(ValueError, match="Unknown"):
        connector(kind="LADDER")


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_anchor_rejects_nonfinite_coordinates(value):
    with pytest.raises(ValueError, match="finite"):
        ConnectorAnchor(value, 0, 0, "a")


def test_anchor_accepts_negative_world_coordinates_and_optional_host():
    anchor = ConnectorAnchor(-16, -32, -64, "a", "room_a", "landing")
    assert (anchor.x, anchor.y, anchor.z, anchor.host_object_id) == (-16, -32, -64, "room_a")


def test_registry_validates_deck_host_and_duplicate_connector_ids():
    registry = VerticalConnectorRegistry(level())
    hosted = connector(source=ConnectorAnchor(0, 0, 0, "a", "room_a"))
    registry.add(hosted)
    with pytest.raises(ValueError, match="Duplicate"):
        registry.add(hosted)
    with pytest.raises(ValueError, match="Unknown Deck"):
        registry.add(connector("missing", ConnectorAnchor(0, 0, 0, "missing")))
    with pytest.raises(ValueError, match="different Deck"):
        registry.add(connector("wrong-host", ConnectorAnchor(0, 0, 0, "a", "room_b")))


def test_displacement_distance_and_direction_are_derived():
    item = connector()
    assert item.displacement == (3, 4, 12)
    assert item.horizontal_distance == 5
    assert item.absolute_vertical_distance == 12
    assert item.distance == 13
    assert item.vertical_direction is VerticalDirection.UP
    downward = connector(target=ConnectorAnchor(3, 4, -12, "b"))
    assert downward.signed_vertical_delta == -12
    assert downward.vertical_direction is VerticalDirection.DOWN
    level_item = connector(target=ConnectorAnchor(3, 4, 0, "b"))
    assert level_item.vertical_direction is VerticalDirection.LEVEL


def test_same_point_and_same_deck_different_z_are_valid():
    same = connector(source=ConnectorAnchor(0, 0, 0, "a"),
                     target=ConnectorAnchor(0, 0, 0, "a"))
    vertical = connector("vertical", ConnectorAnchor(0, 0, 0, "a"),
                         ConnectorAnchor(0, 0, 128, "a"))
    assert same.distance == 0 and same.vertical_direction is VerticalDirection.LEVEL
    assert vertical.signed_vertical_delta == 128
    registry = VerticalConnectorRegistry(level()); registry.add(same); registry.add(vertical)


def test_cross_deck_requires_no_xy_overlap_or_hierarchy():
    scene = level()
    scene.rooms[1].x = 4096
    registry = VerticalConnectorRegistry(scene)
    item = connector(target=ConnectorAnchor(4096, 128, 256, "b"))
    registry.add(item)
    assert registry.get("c") is item
    assert registry.spatial_context("c").deck_relation.xy_overlap_ratio == 0


@pytest.mark.parametrize("count", [2, 3, 5])
def test_unbounded_multistop_authoring_and_physical_order(count):
    stops = tuple(ConnectorStop(f"stop_{index}", ConnectorAnchor(0, 0, (count-index)*64, "a"))
                  for index in range(count))
    item = VerticalConnector("lift", "Lift", VerticalConnectorType.LIFT, stops)
    assert item.stops == stops
    assert [stop.anchor.z for stop in item.stops_by_z()] == sorted(stop.anchor.z for stop in stops)


def test_duplicate_stop_ids_and_too_few_stops_are_rejected():
    stop = ConnectorStop("same", ConnectorAnchor(0, 0, 0, "a"))
    with pytest.raises(ValueError, match="at least two"):
        VerticalConnector("c", "C", VerticalConnectorType.LIFT, (stop,))
    with pytest.raises(ValueError, match="Duplicate ConnectorStop"):
        VerticalConnector("c", "C", VerticalConnectorType.LIFT, (stop, stop))


def test_anchor_replacement_updates_derived_values_without_geometry_changes():
    scene = level(); registry = VerticalConnectorRegistry(scene)
    brushes = scene.generate_brushes(); registry.add(connector())
    updated = registry.replace_anchor("c", "target", ConnectorAnchor(6, 8, 24, "b"))
    assert updated.displacement == (6, 8, 24)
    assert scene.generate_brushes() == brushes


def test_queries_removal_and_reference_safety():
    scene = level(); registry = VerticalConnectorRegistry(scene); registry.add(connector())
    assert registry.by_source_deck("a")[0].id == "c"
    assert registry.by_target_deck("b")[0].id == "c"
    assert registry.involving_deck("b")[0].id == "c"
    with pytest.raises(ValueError, match="referenced"):
        registry.remove_deck("b")
    registry.remove("c")
    assert registry.list() == ()


def test_host_deletion_is_refused_while_referenced():
    scene = level(); registry = VerticalConnectorRegistry(scene)
    registry.add(connector(source=ConnectorAnchor(0, 0, 0, "a", "room_a")))
    with pytest.raises(ValueError, match="referenced"):
        registry.remove_host_object("room_a")


def test_m8_3_context_is_live_not_copied():
    scene = level(); registry = VerticalConnectorRegistry(scene); registry.add(connector())
    before = registry.spatial_context("c").deck_relation.vertical_gap
    scene.rooms[1].z = 512
    after = registry.spatial_context("c").deck_relation.vertical_gap
    assert after > before
