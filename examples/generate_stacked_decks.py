"""Generate M8.3 geometry plus a separate deterministic spatial report."""

from dataclasses import asdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.deck_spatial import DeckRelationshipModel, DeckStack, relation_between
from dmd.core.height_profile import BuiltInHeight
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def build_demo():
    deck_specs = [
        ("a_main", "A Main"), ("a_upper", "A Upper"),
        ("b_main", "B Main"), ("b_upper", "B Upper"),
        ("exterior", "Exterior Region"),
        ("local_main", "Local Main"), ("local_upper", "Local Upper"),
    ]
    decks = [DeckRegion(deck_id, name) for deck_id, name in deck_specs]
    rooms = [
        Room("a_main_room", 0, 0, 0, 256, 256, BuiltInHeight("doom3_160"), deck_id="a_main"),
        Room("a_upper_room", 0, 0, 256, 256, 256, BuiltInHeight("doom3_160"), deck_id="a_upper"),
        Room("b_main_room", 1024, 0, 0, 384, 320, BuiltInHeight("doom3_160"), deck_id="b_main"),
        Room("b_upper_room", 1184, 96, 224, 256, 224, BuiltInHeight("doom3_144"), deck_id="b_upper"),
        Room("exterior_room", 2048, 0, 0, 1024, 768, BuiltInHeight("doom3_160"), deck_id="exterior"),
        Room("local_main_room", 2304, 192, 256, 256, 256, BuiltInHeight("doom3_160"), deck_id="local_main"),
        Room("local_upper_room", 2304, 192, 512, 224, 224, BuiltInHeight("doom3_128"), deck_id="local_upper"),
    ]
    level = Level("m8_3", decks=decks, rooms=rooms)
    model = DeckRelationshipModel(level)
    model.add_stack(DeckStack("building_a", "Building A", ("a_main", "a_upper")))
    model.add_stack(DeckStack("building_b", "Building B", ("b_main", "b_upper")))
    model.add_stack(DeckStack("local_building", "Local Building", ("local_main", "local_upper")))
    model.set_parent("local_main", "exterior")
    model.set_parent("local_upper", "exterior")
    pairs = [
        ("a_main", "a_upper"), ("b_main", "b_upper"),
        ("local_main", "local_upper"), ("exterior", "local_main"),
    ]
    relationships = []
    for first, second in pairs:
        data = asdict(relation_between(level, first, second))
        data["xy_relation"] = data["xy_relation"].value
        data["z_relation"] = data["z_relation"].value
        relationships.append(data)
    report = {
        "analysis": "BOUND_BASED",
        "tolerance": 1e-6,
        "decks": [{
            "id": deck.id,
            "name": deck.name,
            "members": [obj.name for obj in level.members_of(deck.id)],
            "bounds": asdict(level.deck_bounds(deck.id)),
            "parent_deck_id": model.parents.get(deck.id),
        } for deck in decks],
        "deck_stacks": [asdict(stack) for stack in model.stacks],
        "relationships": relationships,
    }
    return Project("DMD M8.3 Stacked Decks", levels=[level]), report


if __name__ == "__main__":
    output_dir = ROOT / "examples" / "generated"
    map_path = output_dir / "dmd_m8_3_stacked_decks.map"
    report_path = output_dir / "dmd_m8_3_stacked_decks.json"
    project, report = build_demo()
    Doom3MapExporter().export_project(project, map_path)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(map_path)
    print(report_path)
