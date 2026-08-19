"""Generate the combined M7.0/M7.1 DoomEdit reference map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.bevel import BevelDefinition, BevelMode, apply_bevel, apply_to_all_compatible_corners
from dmd.core.boundary import BoundaryPath
from dmd.core.footprint import Footprint2D, Vertex
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def footprint(points, prefix):
    return Footprint2D(vertices=[Vertex(f"{prefix}_v{i}", x, y) for i, (x, y) in enumerate(points)])


def rectangle(x, y, width=512, depth=512, prefix="r"):
    return footprint([(x, y), (x + width, y), (x + width, y + depth), (x, y + depth)], prefix)


def path_for(shape, path_id):
    return BoundaryPath.from_footprint(path_id, shape)


def main():
    rooms = []
    one = path_for(rectangle(0, 0, prefix="a"), "room-a")
    apply_bevel(one, BevelDefinition("room-a-chamfer", "a_v1", BevelMode.CHAMFER, 64))
    rooms.append(Room.from_footprint("Room A - one chamfer", one.evaluate(), 16, 256))

    four = path_for(rectangle(768, 0, prefix="b"), "room-b")
    apply_to_all_compatible_corners(four, BevelMode.CHAMFER, 64, id_prefix="room-b")
    rooms.append(Room.from_footprint("Room B - four chamfers", four.evaluate(), 16, 256))

    rounded = path_for(rectangle(1536, 0, prefix="c"), "room-c")
    apply_bevel(rounded, BevelDefinition(
        "room-c-bevel", "c_v1", BevelMode.POLYGONAL_BEVEL, 96, 4,
    ))
    rooms.append(Room.from_footprint("Room C - polygonal bevel", rounded.evaluate(), 16, 256))

    rhombus = path_for(footprint(
        [(256, 768), (512, 960), (256, 1152), (0, 960)], "d",
    ), "room-d")
    apply_bevel(rhombus, BevelDefinition("room-d-chamfer", "d_v1", BevelMode.CHAMFER, 48))
    rooms.append(Room.from_footprint("Room D - rhombus", rhombus.evaluate(), 16, 256))

    concave = path_for(footprint([
        (768, 768), (1344, 768), (1344, 960),
        (1088, 960), (1088, 1280), (768, 1280),
    ], "e"), "room-e")
    apply_bevel(concave, BevelDefinition("room-e-chamfer", "e_v1", BevelMode.CHAMFER, 48))
    rooms.append(Room.from_footprint("Room E - concave outer chamfer", concave.evaluate(), 16, 256))

    solid_path = path_for(rectangle(1536, 832, 320, 320, "s"), "solid-a")
    apply_to_all_compatible_corners(
        solid_path, BevelMode.POLYGONAL_BEVEL, 48, 3, "solid-a",
    )
    level = Level(
        "M7.1", rooms=rooms,
        solids=[Solid("Solid A", solid_path.evaluate(), 16, 192)],
    )
    output = ROOT / "examples" / "generated" / "dmd_m7_1_bevel_geometry.map"
    Doom3MapExporter().export_project(Project("DMD M7.0 + M7.1", levels=[level]), output)
    print(output)


if __name__ == "__main__":
    main()
