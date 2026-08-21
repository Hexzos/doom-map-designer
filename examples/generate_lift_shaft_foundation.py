"""Generate the deterministic M8.4.4 static lift/shaft demo and report."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.lift import LiftClearance, LiftConnector, LiftPlatform, LiftShaft
from dmd.core.project import Project
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def lift(identifier, center, stop_specs, preview, shaft_size, platform_size, clearance):
    cx, cy = center
    stops = tuple(ConnectorStop(sid, ConnectorAnchor(cx, cy, z, deck), label)
                  for sid, z, deck, label in stop_specs)
    connector = VerticalConnector(identifier, identifier, VerticalConnectorType.LIFT, stops)
    low, high = min(s.anchor.z for s in stops), max(s.anchor.z for s in stops)
    shaft = LiftShaft(cx, cy, *shaft_size, low - 32, high + 32, 8, "textures/base_wall/lfwall27d")
    platform = LiftPlatform(*platform_size, "textures/base_floor/lfloor4")
    return LiftConnector(connector, shaft, platform, clearance, preview)


def report_item(item):
    shaft, platform, clearance = item.shaft, item.platform, item.clearance
    return {
        "connector_id": item.id,
        "stops": [{"id": s.id, "authoring_order": i, "physical_z": s.anchor.z,
                   "deck": s.anchor.deck_id, "label": s.label} for i, s in enumerate(item.stops)],
        "authoring_order": [s.id for s in item.stops],
        "physical_z_order": [s.id for s in item.physical_stops],
        "shaft_dimension_convention": "INNER_CLEAR_PLUS_WALL_THICKNESS",
        "shaft": {"center_x": shaft.center_x, "center_y": shaft.center_y,
                  "inner_width": shaft.inner_width, "inner_depth": shaft.inner_depth,
                  "outer_width": shaft.outer_width, "outer_depth": shaft.outer_depth,
                  "bottom_z": shaft.bottom_z, "top_z": shaft.top_z, "wall_thickness": shaft.wall_thickness},
        "platform": {"width": platform.width, "depth": platform.depth, "thickness": platform.thickness},
        "clearance": {name: getattr(clearance, name) for name in ("left", "right", "front", "back", "above", "below")},
        "travel_resolution": item.travel_resolution.value,
        "travel_span": item.travel_span,
        "travel_vector": item.travel_vector,
        "preview_stop": item.preview_stop_id,
        "platform_top_z": item.platform_top_z,
        "platform_bottom_z": item.platform_bottom_z,
        "grid_16_compatible": item.aligned_to_16,
        "grid_8_compatible": item.aligned_to_8,
        "warnings": item.warnings,
        "generated_shaft_brush_count": len(item.generate_shaft_brushes()),
        "generated_platform_brush_count": len(item.generate_platform_brushes()),
        "total_brush_count": len(item.generate_brushes()),
    }


def build_demo():
    decks = [DeckRegion("main", "Main"), DeckRegion("upper", "Upper"), DeckRegion("lab", "Lab")]
    # A larger sealed world room contains the open-ended architectural shafts.
    level = Level("m8_4_4", decks=decks,
                  rooms=[Room("sealed_validation_world", -512, -512, -64, 2048, 1024, 576, deck_id="main")])
    lifts = [
        lift("lift_a_two_stop", (0, 0), (("a0", 0, "main", "Lower"), ("a1", 192, "upper", "Upper")),
             "a0", (128, 128), (96, 96, 8), LiftClearance.symmetric(8)),
        lift("lift_b_three_stop", (512, 0), (("b2", 384, "lab", "Lab"), ("b0", 0, "main", "Main"),
             ("b1", 192, "upper", "Upper")), "b1", (160, 144), (112, 96, 12), LiftClearance.symmetric(12)),
        lift("lift_c_asymmetric", (1024, 0), (("c0", 0, "main", "Local low"), ("c1", 160, "main", "Local high")),
             "c1", (144, 128), (104, 88, 8), LiftClearance(8, 16, 12, 20, 8, 8)),
    ]
    return Project("DMD M8.4.4 Lift Shaft Foundation", levels=[level], geometry_generators=lifts), {
        "milestone": "M8.4.4", "static_architectural_foundation": True,
        "parameters_are_custom_authoring_examples_not_presets": True,
        "functional_movement": False, "lifts": [report_item(item) for item in lifts],
    }


if __name__ == "__main__":
    out = ROOT / "examples" / "generated"
    out.mkdir(parents=True, exist_ok=True)
    map_path = out / "dmd_m8_4_4_lift_shaft_foundation.map"
    json_path = out / "dmd_m8_4_4_lift_shaft_foundation.json"
    project, report = build_demo()
    Doom3MapExporter().export_project(project, map_path)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(map_path)
    print(json_path)
