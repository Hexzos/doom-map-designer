"""Generate the deterministic M8.4.6 connector spatial-validation report."""
from dataclasses import asdict
from pathlib import Path
from enum import Enum
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.composite_staircase import CompositeStairShape, CompositeStaircase, StairTurn
from dmd.core.connector_validation import Bounds3D, SpatialObjectBounds, validate_connectors
from dmd.core.lift import LiftClearance, LiftConnector, LiftPlatform, LiftShaft
from dmd.core.moving_platform import MovingPlatform, MovingPlatformConnector
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType


def connector(identifier, kind, points, hosts=None, decks=None):
    hosts = hosts or [None] * len(points); decks = decks or ["main"] * len(points)
    stops = tuple(ConnectorStop(f"{identifier}_{index}", ConnectorAnchor(*point, decks[index], hosts[index]))
                  for index, point in enumerate(points))
    return VerticalConnector(identifier, identifier, kind, stops)


def straight(identifier, x, hosts=None):
    return StraightStaircase(connector(identifier, VerticalConnectorType.STAIRCASE,
                                       ((x, 0, 0), (x+288, 0, 192)), hosts), 64, 16, 24)


def composite(identifier, x):
    base = connector(identifier, VerticalConnectorType.STAIRCASE,
                     ((x, 0, 0), (x+144, 208, 192)))
    return CompositeStaircase(base, CompositeStairShape.L_SHAPED, 64, 16, 24, 64,
                              (1, 0), StairTurn.RIGHT, 6, 16)


def lift(identifier, x, hosts=None):
    base = connector(identifier, VerticalConnectorType.LIFT, ((x, 0, 0), (x, 0, 192)), hosts)
    return LiftConnector(base, LiftShaft(x, 0, 128, 128, -32, 224, 8), LiftPlatform(96, 96, 8),
                         LiftClearance.symmetric(8), f"{identifier}_0")


def moving(identifier, x, hosts=None):
    base = connector(identifier, VerticalConnectorType.MOVING_PLATFORM, ((x, 0, 0), (x, 0, 192)), hosts)
    return MovingPlatformConnector(base, MovingPlatform(96, 64, 8), f"{identifier}_0")


def encode(value):
    if isinstance(value, Enum): return value.value
    raise TypeError(type(value).__name__)


def result_dict(validation):
    return json.loads(json.dumps(asdict(validation), default=encode))


def build_report():
    valid_connectors = (straight("valid_straight", 0), composite("valid_composite", 512),
                        lift("valid_lift", 1024), moving("valid_platform", 1536))
    valid = validate_connectors(valid_connectors)

    stair_conflict = validate_connectors((straight("invalid_stair", 0),), structures=(
        SpatialObjectBounds("unrelated_room", "main", Bounds3D(64, 128, -16, 16, 0, 128)),))
    lift_conflict = validate_connectors((lift("invalid_lift", 0),), structures=(
        SpatialObjectBounds("structural_region", "main", Bounds3D(-80, -60, -80, 80, -32, 224)),))
    platform_conflict = validate_connectors((moving("invalid_platform", 0),), structures=(
        SpatialObjectBounds("travel_obstacle", "main", Bounds3D(-16, 16, -16, 16, 64, 96)),))

    hosted = moving("invalid_host_anchor", 0, hosts=["host_a", None])
    host_conflict = validate_connectors((hosted,), hosts=(
        SpatialObjectBounds("host_a", "main", Bounds3D(256, 384, 256, 384, 0, 128)),))
    cross_conflict = validate_connectors((straight("cross_stair", 0), lift("cross_lift", 128)))

    return {
        "milestone": "M8.4.6",
        "analysis": "BOUND_BASED",
        "validation_mutates_geometry": False,
        "analytical_volumes_exported_as_geometry": False,
        "valid_connectors": result_dict(valid),
        "invalid_warning_cases": {
            "stair_intersects_unrelated_room": result_dict(stair_conflict),
            "lift_shaft_overlaps_structure": result_dict(lift_conflict),
            "moving_platform_swept_volume_conflict": result_dict(platform_conflict),
            "anchor_outside_host": result_dict(host_conflict),
            "cross_connector_reserved_overlap": result_dict(cross_conflict),
        },
    }


if __name__ == "__main__":
    output = ROOT / "examples" / "generated" / "dmd_m8_4_6_connector_validation.json"
    output.write_text(json.dumps(build_report(), indent=2) + "\n", encoding="utf-8")
    print(output)
