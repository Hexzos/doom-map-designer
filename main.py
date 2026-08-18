from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIR))


from dmd.core.footprint import Footprint2D, Vertex
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def main():
    project = Project(name="DMD M4 Editable Footprints")

    legacy_room = Room(
        name="legacy_rectangle",
        x=0,
        y=0,
        z=16,
        width=512,
        depth=512,
        height=256,
    )

    polygon_footprint = Footprint2D(vertices=[
        Vertex("v0", 768, 128),
        Vertex("v1", 896, 0),
        Vertex("v2", 1280, 0),
        Vertex("v3", 1280, 512),
        Vertex("v4", 768, 512),
    ])
    polygon_room = Room.from_footprint(
        "convex_pentagon", polygon_footprint, z=16, height=256,
    )

    edited_footprint = Footprint2D(vertices=[
        Vertex("v0", 1536, 128),
        Vertex("v1", 1664, 0),
        Vertex("v2", 2048, 0),
        Vertex("v3", 2048, 512),
        Vertex("v4", 1536, 512),
    ])
    edited_footprint.move_vertex("v2", 2112, 64)
    edited_room = Room.from_footprint(
        "vertex_edited_pentagon", edited_footprint, z=16, height=256,
    )

    project.add_room(legacy_room)
    project.add_room(polygon_room)
    project.add_room(edited_room)

    exporter = Doom3MapExporter()

    output = exporter.export_project(
        project,
        PROJECT_ROOT
        / "examples"
        / "generated"
        / "dmd_m4_editable_footprints.map",
    )

    print("Doom 3 MAP generated:")
    print(output)


if __name__ == "__main__":
    main()
