"""Generate the M8.4.2 straight-stair geometry and debug report."""

from dataclasses import asdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.straight_staircase import StraightStaircase
from dmd.core.vertical_connector import *
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def make_stair(identifier, name, source, target, width, rise, run):
    connector = VerticalConnector(identifier, name, VerticalConnectorType.STAIRCASE, (
        ConnectorStop("source", source), ConnectorStop("target", target),
    ))
    return StraightStaircase(connector, width, rise, run)


def build_demo():
    level = Level("m8_4_2", decks=[DeckRegion("main", "Main"), DeckRegion("upper", "Upper")],
                  rooms=[Room("validation_room", -512, -512, 0, 256, 256, 160, deck_id="main")])
    stairs = [
        make_stair("same_deck_128", "Same Deck Example",
            ConnectorAnchor(1024, 0, 0, "main"), ConnectorAnchor(1216, 0, 128, "main"),
            128, 16, 24),
        make_stair("cross_deck_192", "Cross Deck Example",
            ConnectorAnchor(1024, 512, 0, "main"), ConnectorAnchor(1024, 800, 192, "upper"),
            96, 16, 24),
        make_stair("downward_128", "Downward Semantics",
            ConnectorAnchor(1728, 192, 128, "upper"), ConnectorAnchor(1536, 192, 0, "main"),
            64, 16, 24),
    ]
    registry = VerticalConnectorRegistry(level)
    for item in stairs: registry.add(item.connector)
    report = {"parameters_are_authoring_examples": True, "stairs": [{
        "id": item.id, "source": asdict(item.connector.source_anchor),
        "target": asdict(item.connector.target_anchor), "width": item.width,
        "rise": item.rise, "run": item.run, "step_count": item.step_count,
        "required_horizontal_run": item.required_horizontal_run,
        "displacement": item.connector.displacement, "physical_forward": item.physical_forward,
        "grid_16_compatible": item.aligned_to_16, "grid_8_compatible": item.aligned_to_8,
        "warnings": item.warnings, "generated_brush_count": len(item.generate_brushes()),
    } for item in stairs]}
    return Project("DMD M8.4.2 Straight Staircase", levels=[level],
                   geometry_generators=stairs), report


if __name__ == "__main__":
    output = ROOT / "examples" / "generated"
    map_path = output / "dmd_m8_4_2_straight_staircase.map"
    json_path = output / "dmd_m8_4_2_straight_staircase.json"
    project, report = build_demo()
    Doom3MapExporter().export_project(project, map_path)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(map_path); print(json_path)
