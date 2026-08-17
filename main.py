from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIR))


from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import connect_rooms_with_corridor
from dmd.objects.room import Room


def main():
    project = Project(name="DMD M2.1 Test")
    level = Level(name="dmd_m2_corridor")

    room_a = Room(
        name="room_a",
        x=0,
        y=0,
        z=16,
        width=512,
        depth=512,
        height=256,
        wall_thickness=16,
        floor_thickness=16,
        ceiling_thickness=16,
    )
    room_b = Room(
        name="room_b",
        x=1120,
        y=0,
        z=16,
        width=512,
        depth=512,
        height=256,
        wall_thickness=16,
        floor_thickness=16,
        ceiling_thickness=16,
    )

    corridor = connect_rooms_with_corridor(
        name="corridor_a",
        room_a=room_a,
        room_b=room_b,
        width=192,
        height=192,
        orientation="x",
        level=level,
    )

    level.add_room(room_a)
    level.add_corridor(corridor)
    level.add_room(room_b)
    project.add_level(level)

    exporter = Doom3MapExporter()

    output = exporter.export_project(
        project,
        PROJECT_ROOT
        / "examples"
        / "generated"
        / "dmd_m2_connectors.map",
    )

    print("Doom 3 MAP generated:")
    print(output)


if __name__ == "__main__":
    main()
