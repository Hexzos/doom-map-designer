"""Generate the final deterministic M8.4 vertical-connector integration."""
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.composite_staircase import CompositeStairShape, CompositeStaircase, StairTurn
from dmd.core.connector_validation import Bounds3D, SpatialObjectBounds, connector_bounds, validate_connectors
from dmd.core.deck_region import DeckRegion
from dmd.core.deck_spatial import DeckRelationshipModel, DeckStack, relation_between
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.level import Level
from dmd.core.lift import LiftClearance, LiftConnector, LiftPlatform, LiftShaft
from dmd.core.moving_platform import MovingPlatform, MovingPlatformConnector
from dmd.core.project import Project
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid


SAFE_MATERIAL = "_emptyname"


def rectangle(name, x1, y1, x2, y2, z, deck):
    footprint = Footprint2D(points=[Point2D(x1, y1), Point2D(x2, y1),
                                    Point2D(x2, y2), Point2D(x1, y2)])
    return Solid(name, footprint, z-16, 16, SAFE_MATERIAL, deck_id=deck)


def base_connector(identifier, kind, specs):
    stops = tuple(ConnectorStop(stop_id, ConnectorAnchor(x, y, z, deck, host), label)
                  for stop_id, x, y, z, deck, host, label in specs)
    return VerticalConnector(identifier, identifier, kind, stops)


def _jsonable(value):
    if isinstance(value, Enum): return value.value
    raise TypeError(type(value).__name__)


def build_integration():
    decks = [DeckRegion("lower", "Lower Deck", 0, 0), DeckRegion("middle", "Middle Deck", 192, 1),
             DeckRegion("upper", "Upper Deck", 384, 2)]
    solids = [
        rectangle("lower_access", -128, -96, 0, 96, 0, "lower"),
        rectangle("middle_access", 288, -96, 400, 96, 192, "middle"),
        rectangle("upper_access", 512, 208, 672, 336, 384, "upper"),
        # Paired walkway edges make MovingPlatform travel visually legible without filling its swept volume.
        rectangle("platform_lower_walkway", 960, -96, 1052, 96, 0, "lower"),
        rectangle("platform_upper_walkway", 1148, -96, 1248, 96, 192, "middle"),
    ]
    level = Level("m8_4_7", decks=decks, solids=solids)
    relationships = DeckRelationshipModel(level)
    relationships.add_stack(DeckStack("integration_stack", "Integration Stack", ("lower", "middle", "upper")))

    straight_base = base_connector("integration_straight", VerticalConnectorType.STAIRCASE, (
        ("straight_lower", 0, 0, 0, "lower", "lower_access", "Lower access"),
        ("straight_middle", 288, 0, 192, "middle", "middle_access", "Middle access")))
    straight = StraightStaircase(straight_base, 64, 16, 24, SAFE_MATERIAL)

    composite_base = base_connector("integration_composite", VerticalConnectorType.STAIRCASE, (
        ("composite_middle", 400, 0, 192, "middle", "middle_access", "Middle access"),
        ("composite_upper", 544, 208, 384, "upper", "upper_access", "Upper access")))
    composite = CompositeStaircase(composite_base, CompositeStairShape.L_SHAPED, 64, 16, 24, 64,
                                   (1, 0), StairTurn.RIGHT, 6, 16, SAFE_MATERIAL)

    lift_base = base_connector("integration_lift", VerticalConnectorType.LIFT, (
        ("lift_lower", 800, 0, 0, "lower", None, "Lower stop"),
        ("lift_middle", 800, 0, 192, "middle", None, "Middle stop"),
        ("lift_upper", 800, 0, 384, "upper", None, "Upper stop")))
    lift = LiftConnector(lift_base, LiftShaft(800, 0, 128, 128, -32, 416, 8, SAFE_MATERIAL),
                         LiftPlatform(96, 96, 8, SAFE_MATERIAL), LiftClearance.symmetric(8), "lift_middle")

    platform_base = base_connector("integration_platform", VerticalConnectorType.MOVING_PLATFORM, (
        ("platform_lower", 1100, 0, 0, "lower", None, "Lower position"),
        ("platform_middle", 1100, 0, 192, "middle", None, "Middle position")))
    platform = MovingPlatformConnector(platform_base, MovingPlatform(96, 64, 8, SAFE_MATERIAL), "platform_lower")
    connectors = (straight, composite, lift, platform)

    hosts = tuple(SpatialObjectBounds(solid.name, solid.deck_id,
                  Bounds3D(solid.footprint.bounds.min_x, solid.footprint.bounds.max_x,
                           solid.footprint.bounds.min_y, solid.footprint.bounds.max_y,
                           solid.z, solid.z+solid.height)) for solid in solids)
    validation = validate_connectors(connectors, hosts=hosts)
    if validation.summary.errors:
        raise RuntimeError(f"Integration has {validation.summary.errors} validation errors")

    shell = Room("sealed_integration_world", -256, -384, -64, 1664, 960, 576,
                 material=SAFE_MATERIAL)
    project = Project("DMD M8.4.7 Vertical Connector Integration", levels=[level], rooms=[shell],
                      geometry_generators=list(connectors))

    deck_report = []
    for deck in decks:
        bounds = level.deck_bounds(deck.id)
        deck_report.append({"id": deck.id, "name": deck.name, "reference_z": deck.reference_z,
                            "display_order": deck.display_order, "bounds": asdict(bounds),
                            "members": [item.name for item in level.members_of(deck.id)]})
    relations = []
    for source, target in (("lower", "middle"), ("middle", "upper"), ("lower", "upper")):
        relation = asdict(relation_between(level, source, target))
        relations.append(json.loads(json.dumps(relation, default=_jsonable)))

    connector_report = []
    for item in connectors:
        structural, reserved = connector_bounds(item)
        entry = {"id": item.id, "type": item.connector.connector_type.value,
                 "source_deck": item.connector.source_anchor.deck_id,
                 "target_deck": item.connector.target_anchor.deck_id,
                 "anchors": [asdict(stop) for stop in item.connector.stops],
                 "host_references": [stop.anchor.host_object_id for stop in item.connector.stops],
                 "structural_bounds": asdict(structural), "reserved_bounds": asdict(reserved)}
        if isinstance(item, StraightStaircase):
            entry["straight_stair"] = {"width": item.width, "rise": item.rise, "run": item.run,
                                       "step_count": item.step_count}
        elif isinstance(item, CompositeStaircase):
            entry["composite_stair"] = {"shape": item.shape.value, "width": item.width,
                                        "rise": item.rise, "run": item.run,
                                        "flight_steps": item.flight_step_counts,
                                        "landing_bounds": asdict(connector_bounds(item)[0])}
        elif isinstance(item, LiftConnector):
            entry["lift"] = {"shaft": asdict(item.shaft), "clear_volume": asdict(reserved),
                             "stops": [asdict(stop) for stop in item.stops],
                             "preview_stop": item.preview_stop_id}
        else:
            entry["moving_platform"] = {"platform": asdict(item.platform),
                                        "positions": [asdict(stop) for stop in item.positions],
                                        "travel_vectors": item.travel_vectors,
                                        "swept_volume": asdict(item.swept_volume),
                                        "preview_position": item.preview_position_id}
        connector_report.append(entry)
    report = {"milestone": "M8.4.7", "workflow": ["SVG MODE", "BRUSH MODE", "3D MODE", ".map", "DoomEdit"],
              "runtime_movement": False, "reserved_spaces_exported_as_solids": False,
              "decks": deck_report, "deck_stack": asdict(relationships.stacks[0]),
              "deck_relationships": relations, "connectors": connector_report,
              "validation": json.loads(json.dumps(asdict(validation), default=_jsonable))}
    return project, level, relationships, connectors, hosts, validation, report


if __name__ == "__main__":
    output = ROOT / "examples" / "generated"
    map_path = output / "dmd_m8_4_7_vertical_connector_integration.map"
    json_path = output / "dmd_m8_4_7_vertical_connector_integration.json"
    project, _, _, _, _, _, report = build_integration()
    Doom3MapExporter().export_project(project, map_path)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(map_path)
    print(json_path)
