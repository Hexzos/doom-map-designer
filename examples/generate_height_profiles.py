"""Generate the focused M8.1.3 Height Profiles validation map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.height_profile import BuiltInHeight, CustomHeight
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def build_project() -> Project:
    rooms = [
        Room("profile_128", 0, 0, 0, 256, 256, BuiltInHeight("doom3_128")),
        Room("profile_144", 384, 0, 0, 256, 256, BuiltInHeight("doom3_144")),
        Room("profile_160_low", 768, 0, 0, 256, 256, BuiltInHeight("doom3_160")),
        Room("profile_192", 0, 384, 0, 256, 256, BuiltInHeight("doom3_192")),
        Room("profile_256", 384, 384, 0, 256, 256, BuiltInHeight("doom3_256")),
        Room("custom_176", 768, 384, 0, 256, 256, CustomHeight(176)),
        # Same reusable profile as profile_160_low, independent placement.
        Room("profile_160_elevated", 1152, 384, 256, 256, 256,
             BuiltInHeight("doom3_160")),
    ]
    corridor = Corridor(
        "profile_corridor_144", 1024, 96, 0, 64, 256,
        BuiltInHeight("doom3_144"), start_cap=True, end_cap=True,
        orientation="x",
    )
    return Project(
        "DMD M8.1.3 Height Profiles",
        levels=[Level("m8_1_3_height_profiles", rooms=rooms, corridors=[corridor])],
    )


if __name__ == "__main__":
    output = ROOT / "examples" / "generated" / "dmd_m8_1_3_height_profiles.map"
    Doom3MapExporter().export_project(build_project(), output)
    print(output)

