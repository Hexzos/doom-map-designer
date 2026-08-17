from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIR))


from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def main():
    project = Project(name="DMD M1 Test")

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
        x=1024,
        y=0,
        z=16,
        width=512,
        depth=512,
        height=256,
        wall_thickness=16,
        floor_thickness=16,
        ceiling_thickness=16,
    )

    project.add_room(room_a)
    project.add_room(room_b)

    exporter = Doom3MapExporter()

    output = exporter.export_project(
        project,
        PROJECT_ROOT
        / "examples"
        / "generated"
        / "dmd_m1_two_rooms.map",
    )

    print("Doom 3 MAP generated:")
    print(output)


if __name__ == "__main__":
    main()
