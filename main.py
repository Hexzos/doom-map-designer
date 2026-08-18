from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIR))


from dmd.core.deck import Deck
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import connect_rooms_with_corridor
from dmd.objects.room import Room


def main():
    project = Project(name="DMD M3 Final Multi-Deck Test")
    level = Level(name="dmd_m3_multideck_layout")
    level.add_deck(Deck("deck_0", "Lower Deck", 0, 16))
    level.add_deck(Deck("deck_1", "Upper Deck", 1, 400))

    room_a = Room(
        name="room_a",
        x=0,
        y=0,
        z=None,
        width=512,
        depth=512,
        height=256,
        wall_thickness=16,
        floor_thickness=16,
        ceiling_thickness=16,
        deck_id="deck_0",
    )
    room_b = Room(
        name="room_b",
        x=1024,
        y=0,
        z=None,
        width=512,
        depth=512,
        height=256,
        wall_thickness=16,
        floor_thickness=16,
        ceiling_thickness=16,
        deck_id="deck_0",
    )

    corridor_ab = connect_rooms_with_corridor(
        "corridor_ab", room_a, room_b, 192, 192, "x", level=level,
    )
    level.add_room(room_a)
    level.add_corridor(corridor_ab)
    level.add_room(room_b)

    room_c = Room(
        name="room_c",
        x=256,
        y=640,
        z=None,
        width=512,
        depth=512,
        height=256,
        deck_id="deck_1",
    )
    room_d = Room(
        name="room_d",
        x=1280,
        y=640,
        z=None,
        width=512,
        depth=512,
        height=256,
        deck_id="deck_1",
    )
    corridor_cd = connect_rooms_with_corridor(
        "corridor_cd", room_c, room_d, 192, 192, "x", level=level,
    )
    level.add_room(room_c)
    level.add_corridor(corridor_cd)
    level.add_room(room_d)

    room_e = Room(
        name="room_e",
        x=768,
        y=1280,
        z=None,
        width=512,
        depth=512,
        height=256,
        deck_id="deck_1",
        z_offset=64,
    )
    level.add_room(room_e)
    project.add_level(level)

    exporter = Doom3MapExporter()

    output = exporter.export_project(
        project,
        PROJECT_ROOT
        / "examples"
        / "generated"
        / "dmd_m3_multideck_layout.map",
    )

    print("Doom 3 MAP generated:")
    print(output)


if __name__ == "__main__":
    main()
