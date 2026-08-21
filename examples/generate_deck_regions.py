"""Generate the M8.2 geometry-only map and separate Deck analysis report."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.deck_region import DeckRegion
from dmd.core.height_profile import BuiltInHeight
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def build_demo():
    main = DeckRegion("deck_main", "Main", reference_z=0, display_order=1)
    upper = DeckRegion("deck_upper", "Upper", reference_z=256, display_order=2)
    level = Level(
        "m8_2",
        decks=[main, upper],
        rooms=[
            Room("room_a", 0, 0, 0, 256, 256, BuiltInHeight("doom3_160"), deck_id=main.id),
            Room("room_b", 384, 0, 16, 256, 256, BuiltInHeight("doom3_192"), deck_id=main.id),
            Room("room_c", 0, 512, 256, 256, 256, BuiltInHeight("doom3_160"), deck_id=upper.id),
            Room("room_d", 384, 512, 320, 256, 256, BuiltInHeight("doom3_128"), deck_id=upper.id),
        ],
        corridors=[Corridor(
            "corridor_a", 256, 96, 0, 128, 128, BuiltInHeight("doom3_144"),
            orientation="x", start_cap=True, end_cap=True, deck_id=main.id,
        )],
    )
    level.validate_deck_membership()
    decks = []
    for deck in level.decks:
        bounds = level.deck_bounds(deck.id)
        decks.append({
            "id": deck.id,
            "name": deck.name,
            "reference_z": deck.reference_z,
            "members": [
                {
                    "id": obj.name,
                    "type": type(obj).__name__,
                    "base_z": obj.effective_z(level),
                    "clear_height": obj.clear_height,
                }
                for obj in level.members_of(deck.id)
            ],
            "bounds": vars(bounds) if bounds else None,
        })
    return Project("DMD M8.2 Deck Regions", levels=[level]), {"decks": decks}


if __name__ == "__main__":
    output_dir = ROOT / "examples" / "generated"
    map_path = output_dir / "dmd_m8_2_deck_regions.map"
    report_path = output_dir / "dmd_m8_2_deck_regions.json"
    project, report = build_demo()
    Doom3MapExporter().export_project(project, map_path)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(map_path)
    print(report_path)
