"""Generate the intentionally simple M8.0 vertical-foundation reference map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def build_project() -> Project:
    room_a = Room("m8_room_a", 0, 0, 0, 256, 256, 160)
    corridor = Corridor(
        "m8_corridor", 256, 96, 0, 64, 256, 192,
        start_cap=True, end_cap=True, orientation="x",
    )
    room_b = Room("m8_room_b", 512, 0, 0, 256, 256, 256)
    room_c = Room("m8_room_c_elevated", 0, 512, 192, 256, 256, 160)
    return Project(
        "DMD M8.0 Vertical Architecture Foundation",
        levels=[Level("m8_vertical_foundation", rooms=[room_a, room_b, room_c],
                      corridors=[corridor])],
    )


if __name__ == "__main__":
    output = ROOT / "examples" / "generated" / "dmd_m8_0_vertical_foundation.map"
    Doom3MapExporter().export_project(build_project(), output)
    print(output)
