"""M8.4.1 semantic vertical connectors; no geometry generation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import hypot, isfinite, sqrt

from dmd.core.deck_spatial import DeckSpatialRelation, relation_between


class VerticalConnectorType(str, Enum):
    STAIRCASE = "STAIRCASE"
    LIFT = "LIFT"
    MOVING_PLATFORM = "MOVING_PLATFORM"
    RAMP = "RAMP"
    VERTICAL_SHAFT = "VERTICAL_SHAFT"
    GENERIC = "GENERIC"


class VerticalDirection(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    LEVEL = "LEVEL"


@dataclass(frozen=True)
class ConnectorAnchor:
    x: float
    y: float
    z: float
    deck_id: str
    host_object_id: str | None = None
    label: str | None = None

    def __post_init__(self) -> None:
        if not self.deck_id:
            raise ValueError("ConnectorAnchor Deck ID must not be empty")
        for name in ("x", "y", "z"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"ConnectorAnchor {name} must be numeric")
            if not isfinite(value):
                raise ValueError(f"ConnectorAnchor {name} must be finite")


@dataclass(frozen=True)
class ConnectorStop:
    id: str
    anchor: ConnectorAnchor
    label: str | None = None

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("ConnectorStop ID must not be empty")


@dataclass(frozen=True)
class VerticalConnector:
    id: str
    name: str
    connector_type: VerticalConnectorType
    stops: tuple[ConnectorStop, ...]

    def __post_init__(self) -> None:
        if not self.id or not self.name:
            raise ValueError("VerticalConnector ID and name must not be empty")
        if not isinstance(self.connector_type, VerticalConnectorType):
            raise ValueError("Unknown VerticalConnector type")
        if len(self.stops) < 2:
            raise ValueError("VerticalConnector requires at least two stops")
        ids = [stop.id for stop in self.stops]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate ConnectorStop ID")

    @property
    def source_anchor(self) -> ConnectorAnchor:
        return self.stops[0].anchor

    @property
    def target_anchor(self) -> ConnectorAnchor:
        return self.stops[-1].anchor

    @property
    def delta_x(self) -> float:
        return self.target_anchor.x - self.source_anchor.x

    @property
    def delta_y(self) -> float:
        return self.target_anchor.y - self.source_anchor.y

    @property
    def signed_vertical_delta(self) -> float:
        return self.target_anchor.z - self.source_anchor.z

    @property
    def absolute_vertical_distance(self) -> float:
        return abs(self.signed_vertical_delta)

    @property
    def horizontal_distance(self) -> float:
        return hypot(self.delta_x, self.delta_y)

    @property
    def displacement(self) -> tuple[float, float, float]:
        return self.delta_x, self.delta_y, self.signed_vertical_delta

    @property
    def distance(self) -> float:
        return sqrt(self.delta_x ** 2 + self.delta_y ** 2 + self.signed_vertical_delta ** 2)

    @property
    def vertical_direction(self) -> VerticalDirection:
        return (VerticalDirection.UP if self.signed_vertical_delta > 0
                else VerticalDirection.DOWN if self.signed_vertical_delta < 0
                else VerticalDirection.LEVEL)

    def stops_by_z(self) -> tuple[ConnectorStop, ...]:
        return tuple(sorted(self.stops, key=lambda stop: stop.anchor.z))

    def with_replaced_anchor(self, stop_id: str, anchor: ConnectorAnchor):
        if stop_id not in {stop.id for stop in self.stops}:
            raise ValueError(f"Unknown ConnectorStop ID: {stop_id}")
        return replace(self, stops=tuple(
            replace(stop, anchor=anchor) if stop.id == stop_id else stop
            for stop in self.stops
        ))


@dataclass(frozen=True)
class ConnectorSpatialContext:
    displacement: tuple[float, float, float]
    deck_relation: DeckSpatialRelation | None


class VerticalConnectorRegistry:
    def __init__(self, level):
        self.level = level
        self._connectors: dict[str, VerticalConnector] = {}

    def _host(self, host_id: str):
        matches = [obj for obj in self.level.iter_architectural_objects()
                   if obj.name == host_id]
        if len(matches) != 1:
            raise ValueError(f"Unknown or ambiguous host object ID: {host_id}")
        return matches[0]

    def validate_anchor(self, anchor: ConnectorAnchor) -> None:
        self.level.get_deck(anchor.deck_id)
        if anchor.host_object_id is not None:
            host = self._host(anchor.host_object_id)
            if (host.deck_id or "default") != anchor.deck_id:
                raise ValueError("ConnectorAnchor host belongs to a different Deck")

    def add(self, connector: VerticalConnector) -> None:
        if connector.id in self._connectors:
            raise ValueError(f"Duplicate VerticalConnector ID: {connector.id}")
        for stop in connector.stops:
            self.validate_anchor(stop.anchor)
        self._connectors[connector.id] = connector

    def get(self, connector_id: str) -> VerticalConnector:
        try:
            return self._connectors[connector_id]
        except KeyError as exc:
            raise ValueError(f"Unknown VerticalConnector ID: {connector_id}") from exc

    def list(self) -> tuple[VerticalConnector, ...]:
        return tuple(self._connectors.values())

    def remove(self, connector_id: str) -> VerticalConnector:
        connector = self.get(connector_id)
        del self._connectors[connector_id]
        return connector

    def replace_anchor(self, connector_id: str, stop_id: str,
                       anchor: ConnectorAnchor) -> VerticalConnector:
        self.validate_anchor(anchor)
        updated = self.get(connector_id).with_replaced_anchor(stop_id, anchor)
        self._connectors[connector_id] = updated
        return updated

    def involving_deck(self, deck_id: str) -> tuple[VerticalConnector, ...]:
        self.level.get_deck(deck_id)
        return tuple(connector for connector in self._connectors.values()
                     if any(stop.anchor.deck_id == deck_id for stop in connector.stops))

    def by_source_deck(self, deck_id: str) -> tuple[VerticalConnector, ...]:
        return tuple(item for item in self.involving_deck(deck_id)
                     if item.source_anchor.deck_id == deck_id)

    def by_target_deck(self, deck_id: str) -> tuple[VerticalConnector, ...]:
        return tuple(item for item in self.involving_deck(deck_id)
                     if item.target_anchor.deck_id == deck_id)

    def spatial_context(self, connector_id: str) -> ConnectorSpatialContext:
        connector = self.get(connector_id)
        source, target = connector.source_anchor.deck_id, connector.target_anchor.deck_id
        relation = None if source == target else relation_between(self.level, source, target)
        return ConnectorSpatialContext(connector.displacement, relation)

    def remove_deck(self, deck_id: str):
        if self.involving_deck(deck_id):
            raise ValueError("Cannot remove a Deck referenced by VerticalConnectors")
        return self.level.remove_deck(deck_id)

    def remove_host_object(self, host_id: str) -> None:
        if any(stop.anchor.host_object_id == host_id
               for connector in self._connectors.values() for stop in connector.stops):
            raise ValueError("Cannot remove an object referenced by VerticalConnectors")
        host = self._host(host_id)
        for collection in (self.level.rooms, self.level.corridors, self.level.solids):
            if host in collection:
                collection.remove(host)
                return
