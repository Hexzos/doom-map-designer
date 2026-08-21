"""Write the deterministic M8.4.1 semantic-only connector demonstration."""

from dataclasses import asdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.vertical_connector import *
from dmd.objects.room import Room


def two(connector_id, name, kind, source, target):
    return VerticalConnector(connector_id, name, kind, (
        ConnectorStop("source", source), ConnectorStop("target", target),
    ))


def build_demo():
    level = Level("m8_4_1", decks=[DeckRegion("main", "Main"),
        DeckRegion("upper", "Upper"), DeckRegion("offset", "Upper Offset")], rooms=[
        Room("main_room", 0, 0, 0, 512, 512, 160, deck_id="main"),
        Room("upper_room", 0, 0, 256, 512, 512, 160, deck_id="upper"),
        Room("offset_room", 1024, 512, 192, 256, 256, 160, deck_id="offset"),
    ])
    registry = VerticalConnectorRegistry(level)
    items = [
        two("same_deck", "Same Deck", VerticalConnectorType.STAIRCASE,
            ConnectorAnchor(0, 0, 0, "main"), ConnectorAnchor(256, 0, 128, "main")),
        two("cross_overlap", "Cross Deck", VerticalConnectorType.GENERIC,
            ConnectorAnchor(0, 0, 0, "main"), ConnectorAnchor(0, 0, 256, "upper")),
        two("cross_offset", "Lateral Cross Deck", VerticalConnectorType.RAMP,
            ConnectorAnchor(0, 0, 0, "main"), ConnectorAnchor(1152, 640, 192, "offset")),
        two("downward", "Downward", VerticalConnectorType.GENERIC,
            ConnectorAnchor(0, 0, 256, "upper"), ConnectorAnchor(0, 0, 0, "main")),
        VerticalConnector("lift_ready", "Lift Stops", VerticalConnectorType.LIFT, tuple(
            ConnectorStop(f"stop_{i}", ConnectorAnchor(64, 64, z, deck))
            for i, (z, deck) in enumerate(((0, "main"), (192, "offset"), (384, "upper")))
        )),
    ]
    for item in items: registry.add(item)
    return {"coordinate_model": "WORLD", "geometry_generated": False, "connectors": [{
        "id": item.id, "name": item.name, "type": item.connector_type.value,
        "stops": [asdict(stop) for stop in item.stops],
        "displacement": item.displacement,
        "horizontal_distance": item.horizontal_distance,
        "signed_vertical_delta": item.signed_vertical_delta,
        "absolute_vertical_distance": item.absolute_vertical_distance,
        "vertical_direction": item.vertical_direction.value,
    } for item in registry.list()]}


if __name__ == "__main__":
    path = ROOT / "examples" / "generated" / "dmd_m8_4_1_vertical_connectors.json"
    path.write_text(json.dumps(build_demo(), indent=2) + "\n", encoding="utf-8")
    print(path)
