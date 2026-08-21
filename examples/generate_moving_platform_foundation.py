"""Generate deterministic M8.4.5 static moving-platform demo artifacts."""
from dataclasses import asdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.moving_platform import MovingPlatform, MovingPlatformConnector
from dmd.core.project import Project
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def moving(identifier, center, specs, preview, dimensions):
    cx, cy = center
    positions = tuple(ConnectorStop(pid, ConnectorAnchor(cx, cy, z, deck, host), label)
                      for pid, z, deck, host, label in specs)
    connector = VerticalConnector(identifier, identifier, VerticalConnectorType.MOVING_PLATFORM, positions)
    # _emptyname is the repository's neutral exporter material; no unverified path is introduced.
    return MovingPlatformConnector(connector, MovingPlatform(*dimensions, material="_emptyname"), preview)


def report_item(item):
    return {
        "connector_id": item.id,
        "platform": {"width": item.platform.width, "depth": item.platform.depth,
                     "thickness": item.platform.thickness, "material": item.platform.material},
        "positions": [{"id": stop.id, "authoring_order": index, "x": stop.anchor.x,
                       "y": stop.anchor.y, "z": stop.anchor.z, "deck": stop.anchor.deck_id,
                       "host": stop.anchor.host_object_id, "label": stop.label}
                      for index, stop in enumerate(item.positions)],
        "path_mode": item.path_mode.value,
        "preview_position": item.preview_position_id,
        "travel_vectors": item.travel_vectors,
        "travel_distances": item.travel_distances,
        "vertical_deltas": item.vertical_deltas,
        "horizontal_distances": item.horizontal_distances,
        "vertical_travel_validated": item.vertical_travel,
        "swept_volume": asdict(item.swept_volume),
        "travel_volume_exported_as_solid": False,
        "platform_top_z": item.platform_top_z,
        "platform_bottom_z": item.platform_bottom_z,
        "grid_16_compatible": item.aligned_to_16,
        "grid_8_compatible": item.aligned_to_8,
        "warnings": item.warnings,
        "generated_platform_brush_count": len(item.generate_platform_brushes()),
    }


def build_demo():
    decks = [DeckRegion("main", "Main"), DeckRegion("upper", "Upper")]
    level = Level("m8_4_5", decks=decks,
                  rooms=[Room("sealed_open_test_world", -512, -512, -64, 2304, 1024, 576, deck_id="main")])
    platforms = [
        moving("platform_a_two_position", (0, 0),
               (("a0", 0, "main", None, "Source"), ("a1", 192, "upper", None, "Target")),
               "a0", (96, 64, 8)),
        moving("platform_b_same_deck", (512, 0),
               (("b0", 0, "main", None, "Local lower"), ("b1", 128, "main", None, "Local upper")),
               "b1", (112, 80, 12)),
        moving("platform_c_cross_deck", (1024, 0),
               (("c0", 32, "main", None, "Main"), ("c1", 256, "upper", None, "Upper")),
               "c1", (128, 96, 16)),
        moving("platform_d_three_position", (1536, 0),
               (("d0", 0, "main", None, "Start"), ("d1", 256, "upper", None, "High"),
                ("d2", 128, "main", None, "Return level")), "d2", (88, 72, 8)),
    ]
    project = Project("DMD M8.4.5 Moving Platform Foundation", levels=[level], geometry_generators=platforms)
    report = {"milestone": "M8.4.5", "static_architectural_foundation": True,
              "parameters_are_custom_authoring_examples_not_presets": True,
              "functional_movement": False, "shaft_generated": False,
              "platforms": [report_item(item) for item in platforms]}
    return project, report


if __name__ == "__main__":
    output = ROOT / "examples" / "generated"
    output.mkdir(parents=True, exist_ok=True)
    map_path = output / "dmd_m8_4_5_moving_platform_foundation.map"
    report_path = output / "dmd_m8_4_5_moving_platform_foundation.json"
    project, report = build_demo()
    Doom3MapExporter().export_project(project, map_path)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(map_path)
    print(report_path)
